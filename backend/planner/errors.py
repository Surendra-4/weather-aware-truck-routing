"""Stable errors returned by the planner API."""

MESSAGES = {
    "invalid_request": "Please check the highlighted fields.",
    "same_location": "Origin and destination are the same place.",
    "not_found": "Not found.",
    "method_not_allowed": "Method not allowed.",
    "no_route_found": "No truck route was found between these places.",
    "route_too_long": (
        "This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving."
    ),
    "rate_limited": "Too many requests. Please wait a moment and try again.",
    "internal_error": "Something went wrong on our side. Please try again.",
    "routing_unavailable": (
        "The routing service is unavailable right now. Please try again shortly."
    ),
    "weather_unavailable": (
        "The weather service is unavailable right now. Please try again shortly."
    ),
    "geocoding_unavailable": "Place search is unavailable right now. Please try again shortly.",
    "routing_rate_limited": "The routing service is busy. Please try again in a minute.",
    "weather_rate_limited": "The weather service is busy. Please try again shortly.",
    "upstream_timeout": "A data provider took too long to answer. Please try again.",
}


class PlannerError(Exception):
    """An expected planning failure with a stable machine-readable code."""

    def __init__(
        self,
        code: str,
        message: str | None = None,
        retry_after_s: int | None = None,
        details: dict | None = None,
    ):
        self.code = code
        self.message = message or MESSAGES.get(
            code, "Something went wrong on our side. Please try again."
        )
        self.retry_after_s = retry_after_s
        self.details = details or {}
        super().__init__(self.message)


class RouteTooLongError(PlannerError):
    """Raised when a route exceeds the supported distance or duration."""

    def __init__(self, message: str | None = None):
        super().__init__("route_too_long", message)
