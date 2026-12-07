"""Planner HTTP endpoints."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from django.http import JsonResponse
from django.utils import timezone as dj_timezone
from rest_framework.exceptions import Throttled
from rest_framework.response import Response
from rest_framework.views import APIView

from planner.errors import PlannerError
from planner.exceptions import error_response, parse_json
from planner.serializers import validate_plan
from planner.services.heatmap import heatmap
from planner.services.plan_trip import plan_trip
from planner.throttles import HeatmapThrottle, PlanThrottle, SuggestThrottle


def _iso(value):
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _round(value, digits):
    return round(float(value), digits)


def _place_dict(place):
    return {"label": place.label, "lat": _round(place.lat, 5), "lon": _round(place.lon, 5)}


def _plan_json(plan):
    def checkpoint(c):
        return {
            "index": c.index,
            "mile": _round(c.mile, 1),
            "lat": _round(c.lat, 5),
            "lon": _round(c.lon, 5),
            "eta": _iso(c.eta),
            "weather": {
                "wind_mph": _round(c.weather.wind_mph, 1),
                "gust_mph": _round(c.weather.gust_mph, 1),
                "effective_wind_mph": _round(max(c.weather.wind_mph, c.weather.gust_mph), 1),
                "rain_in_hr": _round(c.weather.rain_in_hr, 3),
                "snow_in_hr": _round(c.weather.snow_in_hr, 3),
            },
            "risk": {
                "level": c.risk.level.value,
                "score": c.risk.level.score,
                "wind_level": c.risk.wind_level.value,
                "rain_level": c.risk.rain_level.value,
                "snow_level": c.risk.snow_level.value,
                "load_rule": c.risk.load_rule,
            },
        }

    def route(r):
        return {
            "id": r.id,
            "rank": r.rank,
            "recommended": r.recommended,
            "distance_mi": _round(r.distance_mi, 1),
            "duration_s": round(r.duration_s),
            "arrive_at": _iso(r.arrive_at),
            "traffic_delay_s": round(r.traffic_delay_s),
            "bbox": [_round(v, 5) for v in r.bbox],
            "summary": {
                "miles_by_level": {
                    level: _round(r.summary.miles_by_level[level], 1)
                    for level in ("low", "moderate", "high", "severe", "no_travel")
                },
                "average_risk": _round(r.summary.average_risk, 3),
                "worst_level": r.summary.worst_level.value,
                "max_wind_mph": _round(r.summary.max_wind_mph, 1),
                "max_gust_mph": _round(r.summary.max_gust_mph, 1),
                "max_rain_in_hr": _round(r.summary.max_rain_in_hr, 3),
                "max_snow_in_hr": _round(r.summary.max_snow_in_hr, 3),
            },
            "segments": [
                {
                    "level": s.level.value,
                    "from_mi": _round(s.from_mi, 1),
                    "to_mi": _round(s.to_mi, 1),
                    "coordinates": [[_round(lon, 5), _round(lat, 5)] for lon, lat in s.coordinates],
                }
                for s in r.segments
            ],
            "checkpoints": [checkpoint(c) for c in r.checkpoints],
        }

    return {
        "trip": {
            "origin": _place_dict(plan.trip.origin),
            "destination": _place_dict(plan.trip.destination),
            "depart_at": _iso(plan.trip.depart_at),
            "load_lb": plan.trip.load_lb,
            "gross_weight_lb": min(plan.trip.load_lb + 35_000, 80_000),
        },
        "sampling": {
            "requested_interval_mi": plan.trip.interval_mi,
            "interval_mi": plan.sampling,
            "adjusted": plan.sampling != plan.trip.interval_mi,
            "reason": (
                f"This trip is {round(max((r.distance_mi for r in plan.routes), default=0), 1)} "
                f"miles long, so weather is sampled every {plan.sampling} miles instead of "
                f"{plan.trip.interval_mi}. The free weather service limits how many points "
                "one trip can use."
                if plan.sampling != plan.trip.interval_mi
                else None
            ),
        },
        "routes": [route(r) for r in plan.routes],
        "recommendation": {
            "route_id": plan.recommendation.route_id,
            "status": plan.recommendation.status,
            "decided_by": plan.recommendation.decided_by,
            "headline": plan.recommendation.headline,
            "reasons": list(plan.recommendation.reasons),
        },
        "heatmap": {
            "start": _iso(plan.heatmap.start),
            "hours": plan.heatmap.hours,
            "cell_size_m": round(plan.heatmap.cell_size_m),
            "points": [[_round(lat, 3), _round(lon, 3)] for lat, lon in plan.heatmap.points],
        },
        "warnings": list(plan.warnings),
    }


def health(request):
    """Return a small liveness response with current UTC time."""
    if request.method != "GET":
        return error_response(PlannerError("method_not_allowed"))
    now = dj_timezone.now().astimezone(UTC).replace(microsecond=0)
    return JsonResponse({"status": "ok", "time": _iso(now)})


class PlannerAPIView(APIView):
    """API view base that preserves the documented error envelope."""

    def handle_exception(self, exc):
        if isinstance(exc, Throttled):
            retry = int(exc.wait or 60)
            return error_response(PlannerError("rate_limited", retry_after_s=retry))
        return super().handle_exception(exc)


class PlanView(PlannerAPIView):
    throttle_classes = [PlanThrottle]
    throttle_scope = "plan"

    def post(self, request):
        started = time.perf_counter()
        try:
            now = dj_timezone.now()
            trip, warnings = validate_plan(parse_json(request), now)
            result = plan_trip(trip, now=now)
            if warnings:
                result = result.__class__(
                    result.trip,
                    result.sampling,
                    result.routes,
                    result.recommendation,
                    result.heatmap,
                    tuple(warnings) + result.warnings,
                )
            response = Response(_plan_json(result))
            compute_ms = (time.perf_counter() - started) * 1000
            response["Server-Timing"] = f"routes;dur=0, weather;dur=0, compute;dur={compute_ms:.1f}"
            return response
        except PlannerError as exc:
            return error_response(exc)
        except Exception:
            return error_response(PlannerError("internal_error"))

    def get(self, request):
        return error_response(PlannerError("method_not_allowed"))


class HeatmapView(PlannerAPIView):
    throttle_classes = [HeatmapThrottle]
    throttle_scope = "heatmap"

    def post(self, request):
        try:
            data = parse_json(request)
            if not isinstance(data, dict):
                raise PlannerError("invalid_request", details={"request": "Enter a JSON object."})
            start_raw = data.get("start")
            try:
                start = datetime.fromisoformat(str(start_raw).replace("Z", "+00:00"))
                if start.tzinfo is None:
                    raise ValueError
                start = start.astimezone(UTC)
            except ValueError as exc:
                raise PlannerError(
                    "invalid_request",
                    details={"start": "Enter an ISO-8601 timestamp with an offset."},
                ) from exc
            now = dj_timezone.now().astimezone(UTC)
            if start.minute or start.second or start.microsecond:
                raise PlannerError(
                    "invalid_request", details={"start": "Start must be on the hour."}
                )
            if start < now - __import__("datetime").timedelta(hours=2) or start > now + __import__(
                "datetime"
            ).timedelta(days=11):
                raise PlannerError(
                    "invalid_request",
                    details={"start": "Start is outside the supported forecast window."},
                )
            if data.get("hours") != 48:
                raise PlannerError("invalid_request", details={"hours": "Hours must be 48."})
            load = data.get("load_lb")
            if not isinstance(load, int) or isinstance(load, bool) or not 0 <= load <= 80_000:
                raise PlannerError(
                    "invalid_request",
                    details={"load_lb": "Load weight must be a whole number from 0 to 80,000 lb."},
                )
            points = data.get("points")
            if not isinstance(points, list) or not 1 <= len(points) <= 150:
                raise PlannerError(
                    "invalid_request", details={"points": "Provide between 1 and 150 points."}
                )
            norm = []
            for point in points:
                if (
                    not isinstance(point, (list, tuple))
                    or len(point) != 2
                    or not all(
                        isinstance(v, (int, float)) and not isinstance(v, bool) for v in point
                    )
                    or not -90 <= point[0] <= 90
                    or not -180 <= point[1] <= 180
                ):
                    raise PlannerError(
                        "invalid_request",
                        details={"points": "Each point must be [latitude, longitude] in range."},
                    )
                norm.append((float(point[0]), float(point[1])))
            result = heatmap(start, norm, load)
            return Response(
                {
                    "start": _iso(result["start"]),
                    "hours": 48,
                    "times": [_iso(value) for value in result["times"]],
                    "severity": result["severity"],
                }
            )
        except PlannerError as exc:
            return error_response(exc)
        except Exception:
            return error_response(PlannerError("internal_error"))

    def get(self, request):
        return error_response(PlannerError("method_not_allowed"))


class SuggestView(PlannerAPIView):
    throttle_classes = [SuggestThrottle]
    throttle_scope = "suggest"

    def get(self, request):
        query = str(request.query_params.get("q", "")).strip()
        if not 3 <= len(query) <= 120:
            return error_response(
                PlannerError(
                    "invalid_request", details={"q": "Enter between 3 and 120 characters."}
                )
            )
        try:
            from planner.services.geocode import suggest

            result = suggest(query)
            return Response(result)
        except PlannerError as exc:
            return error_response(exc)
        except Exception:
            return error_response(PlannerError("geocoding_unavailable"))


def handle_not_found(request, exception=None):
    """Return the documented JSON response for unknown paths."""
    return error_response(PlannerError("not_found"))


def handle_method_not_allowed(request, exception=None):
    """Return the documented JSON response for unsupported methods."""
    return error_response(PlannerError("method_not_allowed"))
