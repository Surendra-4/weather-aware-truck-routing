"""The JSON error envelope every API error is answered with."""

from __future__ import annotations

import json

from django.http import HttpRequest, JsonResponse

from planner.errors import PlannerError


def error_json(error: PlannerError) -> dict:
    """Return the error envelope: ``{"error": {code, message, details, retry_after_s}}``."""
    return {
        "error": {
            "code": error.code,
            "message": error.message,
            "details": error.details,
            "retry_after_s": error.retry_after_s,
        }
    }


def error_response(error: PlannerError) -> JsonResponse:
    """Return the error envelope with the code's HTTP status."""
    return JsonResponse(error_json(error), status=error.status)


def parse_json(request: HttpRequest):
    """Return the request body as parsed JSON, or raise ``invalid_request``."""
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        raise PlannerError("invalid_request", details={"request": "Enter valid JSON."}) from None
