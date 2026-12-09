"""HTTP endpoints. They validate, call a service and format the result."""

from __future__ import annotations

import json
import logging
import zlib
from collections.abc import Iterator
from dataclasses import replace

from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from rest_framework import exceptions as drf_exceptions
from rest_framework.negotiation import BaseContentNegotiation
from rest_framework.response import Response
from rest_framework.views import APIView

from planner.domain.constants import (
    SUGGEST_BROWSER_TTL_S,
    SUGGEST_MAX_CHARS,
    SUGGEST_MIN_CHARS,
    SUGGEST_SHARED_TTL_S,
)
from planner.domain.models import PlanTimings
from planner.errors import PlannerError
from planner.exceptions import error_json, error_response, parse_json
from planner.serializers import (
    heatmap_json,
    iso,
    plan_json,
    routes_found_json,
    suggest_json,
    validate_heatmap,
    validate_plan,
)
from planner.services import geocode
from planner.services.heatmap import heatmap
from planner.services.plan_trip import (
    FoundRoutes,
    find_routes,
    finish_plan,
    plan_trip,
    prepare_routes,
)
from planner.throttles import HeatmapThrottle, PlanThrottle, PrepareThrottle, SuggestThrottle

logger = logging.getLogger(__name__)

# A client that sends this in ``Accept`` gets a plan as lines of JSON, as they are ready.
STREAM_TYPE = "application/x-ndjson"


class JSONOnlyNegotiation(BaseContentNegotiation):
    """Answer in JSON whatever the client's ``Accept`` header or ``format`` parameter says."""

    def select_parser(self, request, parsers):
        return parsers[0]

    def select_renderer(self, request, renderers, format_suffix=None):
        return renderers[0], renderers[0].media_type


class PlannerAPIView(APIView):
    """Base view that answers every failure with the documented error envelope."""

    content_negotiation_class = JSONOnlyNegotiation

    def handle_exception(self, exc):
        if isinstance(exc, PlannerError):
            if exc.status >= 500:
                # The fault is a provider's or ours, not the request's. Only the code
                # is logged: an error's text or a request's address could hold a key.
                logger.warning(
                    "%s answered HTTP %s (%s)", type(self).__name__, exc.status, exc.code
                )
            return error_response(exc)
        if isinstance(exc, drf_exceptions.Throttled):
            wait = int(exc.wait) if exc.wait else 60
            return error_response(PlannerError("rate_limited", retry_after_s=max(1, wait)))
        if isinstance(exc, drf_exceptions.MethodNotAllowed):
            return error_response(PlannerError("method_not_allowed"))
        # Anything else is a bug. Log it with its traceback; the client learns nothing of it.
        logger.exception("Unhandled error in %s", type(self).__name__, exc_info=exc)
        return error_response(PlannerError("internal_error"))


class HealthView(PlannerAPIView):
    """``GET /api/health``: a small answer that also wakes a sleeping server."""

    def get(self, request):
        return Response({"status": "ok", "time": iso(timezone.now())})


def _server_timing(timings: PlanTimings) -> str:
    return (
        f"routes;dur={timings.routes_ms:.0f}, weather;dur={timings.weather_ms:.0f}, "
        f"compute;dur={timings.compute_ms:.0f}"
    )


def _line(body: dict) -> bytes:
    return json.dumps(body, separators=(",", ":")).encode() + b"\n"


def _plan_lines(found: FoundRoutes, warnings: list[str]) -> Iterator[bytes]:
    """Yield a plan as two lines of JSON: its routes at once, then the plan or an error.

    The HTTP status has gone out as 200 by the time the weather is asked for,
    so a failure from here on travels as a line holding the usual error envelope.
    """
    yield _line({"event": "routes", **routes_found_json(found.preview())})
    try:
        plan = finish_plan(found)
        plan = replace(plan, warnings=(*warnings, *plan.warnings))
        body = {"event": "plan", "plan": plan_json(plan), "timing": _server_timing(plan.timings)}
    except PlannerError as error:
        if error.status >= 500:
            logger.warning("A streamed plan ended with HTTP %s (%s)", error.status, error.code)
        body = {"event": "error", **error_json(error)}
    except Exception:
        # A bug. Log it with its traceback; the client learns nothing of it.
        logger.exception("Unhandled error while streaming a plan")
        body = {"event": "error", **error_json(PlannerError("internal_error"))}
    yield _line(body)


def _gzip_lines(lines: Iterator[bytes]) -> Iterator[bytes]:
    """Compress a stream, handing over each line as soon as it has been compressed.

    Django's gzip middleware keeps a short line in its buffer until more data
    follows it, which would hold the routes back until the plan is ready.
    """
    compressor = zlib.compressobj(wbits=zlib.MAX_WBITS | 16)  # 16: the gzip container
    for line in lines:
        yield compressor.compress(line) + compressor.flush(zlib.Z_SYNC_FLUSH)
    yield compressor.flush()


class PlanView(PlannerAPIView):
    """``POST /api/plan``: routes, checkpoints, risk and a recommendation for one trip.

    The answer is one JSON document. A client that asks for ``STREAM_TYPE``
    gets it in two lines instead, so it can show the routes while their weather
    is still being read.
    """

    throttle_classes = [PlanThrottle]

    def post(self, request):
        now = timezone.now()
        trip, warnings = validate_plan(parse_json(request), now)
        if STREAM_TYPE in request.headers.get("Accept", ""):
            # Routes are found before the first byte goes out, so a trip with
            # no route, or a routing failure, is still an ordinary error answer.
            found = find_routes(trip, now=now)
            lines = _plan_lines(found, warnings)
            response = StreamingHttpResponse(content_type=STREAM_TYPE)
            patch_vary_headers(response, ("Accept-Encoding",))
            if "gzip" in request.headers.get("Accept-Encoding", ""):
                lines = _gzip_lines(lines)
                response["Content-Encoding"] = "gzip"
            response.streaming_content = lines
            return response
        plan = plan_trip(trip, now=now)
        plan = replace(plan, warnings=(*warnings, *plan.warnings))
        response = Response(plan_json(plan))
        response["Server-Timing"] = _server_timing(plan.timings)
        return response


class PrepareView(PlannerAPIView):
    """``POST /api/plan/prepare``: find a trip's routes before its plan is asked for.

    It takes the body of ``POST /api/plan`` and answers with no content. The
    page sends it once both places are chosen, so that most of the wait for
    the plan is over by the time "Plan trip" is pressed.
    """

    throttle_classes = [PrepareThrottle]

    def post(self, request):
        now = timezone.now()
        trip, _ = validate_plan(parse_json(request), now)
        prepare_routes(trip, now=now)
        return HttpResponse(status=204)


class HeatmapView(PlannerAPIView):
    """``POST /api/heatmap``: 49 hourly severity values for each grid point of a plan."""

    throttle_classes = [HeatmapThrottle]

    def post(self, request):
        start, load_lb, points = validate_heatmap(parse_json(request), timezone.now())
        return Response(heatmap_json(heatmap(start, points, load_lb)))


class SuggestView(PlannerAPIView):
    """``GET /api/geocode/suggest?q=``: place suggestions for the trip form."""

    throttle_classes = [SuggestThrottle]

    def get(self, request):
        query = str(request.query_params.get("q", "")).strip()
        if not SUGGEST_MIN_CHARS <= len(query) <= SUGGEST_MAX_CHARS:
            raise PlannerError(
                "invalid_request",
                details={
                    "q": f"Enter between {SUGGEST_MIN_CHARS} and {SUGGEST_MAX_CHARS} characters."
                },
            )
        source, places = geocode.suggest(query)
        response = Response(suggest_json(query, source, places))
        if places:
            # The same text finds the same places all day, so a browser and the
            # hosting provider's cache may answer for the server. An empty
            # answer is not kept: it may only mean a provider was down.
            response["Cache-Control"] = (
                f"public, max-age={SUGGEST_BROWSER_TTL_S}, s-maxage={SUGGEST_SHARED_TTL_S}"
            )
        return response


def not_found(request) -> JsonResponse:
    """Answer an unknown path with the error envelope."""
    return error_response(PlannerError("not_found"))


def server_error(request) -> JsonResponse:
    """Answer an error raised outside the API views with the error envelope."""
    return error_response(PlannerError("internal_error"))
