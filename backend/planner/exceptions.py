"""The JSON error envelope every API error is answered with."""

from __future__ import annotations

import json

from django.http import HttpRequest, JsonResponse

from planner.errors import PlannerError

HTTP_STATUS = {
    "invalid_request": 400,
    "same_location": 400,
    "not_found": 404,
    "method_not_allowed": 405,
    "no_route_found": 422,
    "route_too_long": 422,
    "rate_limited": 429,
    "internal_error": 500,
    "routing_unavailable": 502,
    "weather_unavailable": 502,
    "geocoding_unavailable": 502,
    "routing_rate_limited": 503,
    "weather_rate_limited": 503,
    "upstream_timeout": 504,
}


def error_response(error: PlannerError) -> JsonResponse:
    """Return ``{"error": {code, message, details, retry_after_s}}`` with the code's HTTP status."""
    return JsonResponse(
        {
            "error": {
                "code": error.code,
                "message": error.message,
                "details": error.details,
                "retry_after_s": error.retry_after_s,
            }
        },
        status=HTTP_STATUS.get(error.code, 500),
    )


def parse_json(request: HttpRequest):
    """Return the request body as parsed JSON, or raise ``invalid_request``."""
    try:
        return json.loads(request.body or b"{}")
    except (TypeError, ValueError):
        raise PlannerError("invalid_request", details={"request": "Enter valid JSON."}) from None
