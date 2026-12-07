"""Convert planner failures into the documented JSON error envelope."""

from __future__ import annotations

import json

from django.http import JsonResponse

from planner.errors import PlannerError


def error_response(exc: PlannerError, status: int | None = None):
    statuses = {
        "invalid_request": 400,
        "same_location": 400,
        "not_found": 404,
        "method_not_allowed": 405,
        "no_route_found": 422,
        "route_too_long": 422,
        "rate_limited": 429,
        "routing_unavailable": 502,
        "weather_unavailable": 502,
        "geocoding_unavailable": 502,
        "routing_rate_limited": 503,
        "weather_rate_limited": 503,
        "upstream_timeout": 504,
    }
    return JsonResponse(
        {
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": getattr(exc, "details", {}),
                "retry_after_s": exc.retry_after_s,
            }
        },
        status=status or statuses.get(exc.code, 500),
    )


def parse_json(request):
    try:
        return json.loads(request.body or b"{}")
    except (TypeError, ValueError):
        raise PlannerError("invalid_request", details={"request": "Enter valid JSON."}) from None
