"""The JSON error envelope every API error is answered with."""

from __future__ import annotations

import json

from django.http import HttpRequest, JsonResponse

from planner.errors import PlannerError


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
        status=error.status,
    )


def parse_json(request: HttpRequest):
    """Return the request body as parsed JSON, or raise ``invalid_request``."""
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        raise PlannerError("invalid_request", details={"request": "Enter valid JSON."}) from None
