"""HTTP endpoints. They validate, call a service and format the result."""

from __future__ import annotations

import logging
from dataclasses import replace

from django.http import JsonResponse
from django.utils import timezone
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import APIView

from planner.domain.constants import SUGGEST_MAX_CHARS, SUGGEST_MIN_CHARS
from planner.errors import PlannerError
from planner.exceptions import error_response, parse_json
from planner.serializers import (
    heatmap_json,
    iso,
    plan_json,
    validate_heatmap,
    validate_plan,
)
from planner.services import geocode
from planner.services.heatmap import heatmap
from planner.services.plan_trip import plan_trip
from planner.throttles import HeatmapThrottle, PlanThrottle, SuggestThrottle

logger = logging.getLogger(__name__)


class PlannerAPIView(APIView):
    """Base view that answers every failure with the documented error envelope."""

    def handle_exception(self, exc):
        if isinstance(exc, PlannerError):
            return error_response(exc)
        if isinstance(exc, drf_exceptions.Throttled):
            wait = int(exc.wait) if exc.wait else 60
            return error_response(PlannerError("rate_limited", retry_after_s=max(1, wait)))
        if isinstance(exc, drf_exceptions.MethodNotAllowed):
            return error_response(PlannerError("method_not_allowed"))
        if isinstance(exc, drf_exceptions.NotFound):
            return error_response(PlannerError("not_found"))
        if isinstance(exc, (drf_exceptions.ParseError, drf_exceptions.UnsupportedMediaType)):
            return error_response(
                PlannerError("invalid_request", details={"request": "Enter valid JSON."})
            )
        # Anything else is a bug. Log it with its traceback; the client learns nothing of it.
        logger.exception("Unhandled error in %s", type(self).__name__, exc_info=exc)
        return error_response(PlannerError("internal_error"))


class HealthView(PlannerAPIView):
    """``GET /api/health``: a small answer that also wakes a sleeping server."""

    def get(self, request):
        return Response({"status": "ok", "time": iso(timezone.now())})


class PlanView(PlannerAPIView):
    """``POST /api/plan``: routes, checkpoints, risk and a recommendation for one trip."""

    throttle_classes = [PlanThrottle]

    def post(self, request):
        now = timezone.now()
        trip, warnings = validate_plan(parse_json(request), now)
        plan = plan_trip(trip, now=now)
        plan = replace(plan, warnings=(*warnings, *plan.warnings))
        response = Response(plan_json(plan))
        if plan.timings:
            timings = plan.timings
            response["Server-Timing"] = (
                f"routes;dur={timings.routes_ms:.0f}, weather;dur={timings.weather_ms:.0f}, "
                f"compute;dur={timings.compute_ms:.0f}"
            )
        return response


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
        results = [
            {"label": place.label, "lat": round(place.lat, 5), "lon": round(place.lon, 5)}
            for place in places
        ]
        return Response({"query": query, "source": source, "results": results})


def not_found(request, exception=None) -> JsonResponse:
    """Answer an unknown path with the error envelope."""
    return error_response(PlannerError("not_found"))


def server_error(request) -> JsonResponse:
    """Answer an error raised outside the API views with the error envelope."""
    return error_response(PlannerError("internal_error"))
