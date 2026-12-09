"""Stable errors returned by the planner API."""

import logging

logger = logging.getLogger(__name__)

# Every error code with its HTTP status and the message the driver reads.
ERRORS = {
    "invalid_request": (400, "Please check the highlighted fields."),
    "same_location": (400, "Origin and destination are the same place."),
    "not_found": (404, "Not found."),
    "method_not_allowed": (405, "Method not allowed."),
    "no_route_found": (422, "No truck route was found between these places."),
    "route_too_long": (
        422,
        "This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving.",
    ),
    "rate_limited": (429, "Too many requests. Please wait a moment and try again."),
    "internal_error": (500, "Something went wrong on our side. Please try again."),
    "routing_unavailable": (
        502,
        "The routing service is unavailable right now. Please try again shortly.",
    ),
    "weather_unavailable": (
        502,
        "The weather service is unavailable right now. Please try again shortly.",
    ),
    "geocoding_unavailable": (
        502,
        "Place search is unavailable right now. Please try again shortly.",
    ),
    "routing_rate_limited": (503, "The routing service is busy. Please try again in a minute."),
    "weather_rate_limited": (503, "The weather service is busy. Please try again shortly."),
    "upstream_timeout": (504, "A data provider took too long to answer. Please try again."),
}


class PlannerError(Exception):
    """An expected planning failure with a stable machine-readable code.

    The HTTP status and the message come from ``ERRORS``. A code that is not in
    the table is answered as ``internal_error``, and the log names the code.
    """

    def __init__(self, code: str, retry_after_s: int | None = None, details: dict | None = None):
        if code not in ERRORS:
            logger.error("PlannerError was given the unknown code %r", code)
        self.code = code
        self.status, self.message = ERRORS.get(code, ERRORS["internal_error"])
        self.retry_after_s = retry_after_s
        self.details = details or {}
        super().__init__(self.message)
