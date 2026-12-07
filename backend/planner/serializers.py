"""Validation and JSON conversion for planner requests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from planner.domain.geo import haversine_m
from planner.domain.models import Place, TripRequest
from planner.errors import PlannerError


def _invalid(details):
    raise PlannerError("invalid_request", details=details)


def _place(value, field):
    if not isinstance(value, dict):
        _invalid({field: "Enter a place."})
    label = value.get("label")
    lat, lon = value.get("lat"), value.get("lon")
    details = {}
    if not isinstance(label, str) or not label.strip() or len(label) > 200:
        details[f"{field}.label"] = "Enter a place name of 200 characters or fewer."
    if not isinstance(lat, (int, float)) or isinstance(lat, bool) or not -90 <= lat <= 90:
        details[f"{field}.lat"] = "Latitude must be between -90 and 90."
    if not isinstance(lon, (int, float)) or isinstance(lon, bool) or not -180 <= lon <= 180:
        details[f"{field}.lon"] = "Longitude must be between -180 and 180."
    if details:
        _invalid(details)
    return Place(label.strip(), float(lat), float(lon))


def validate_plan(data: Any, now: datetime) -> tuple[TripRequest, list[str]]:
    """Validate API plan input and return an aware UTC TripRequest."""
    if not isinstance(data, dict):
        _invalid({"request": "Enter a JSON object."})
    origin = _place(data.get("origin"), "origin")
    destination = _place(data.get("destination"), "destination")
    if haversine_m((origin.lat, origin.lon), (destination.lat, destination.lon)) <= 1609.344:
        raise PlannerError("same_location")
    raw_depart = data.get("depart_at")
    if not isinstance(raw_depart, str):
        _invalid({"depart_at": "Enter a departure date and time with a UTC offset."})
    try:
        depart = datetime.fromisoformat(raw_depart.replace("Z", "+00:00"))
    except ValueError:
        _invalid({"depart_at": "Enter a valid departure date and time."})
    if depart.tzinfo is None or depart.utcoffset() is None:
        _invalid({"depart_at": "Include a UTC offset."})
    now_utc = now.astimezone(UTC)
    depart = depart.astimezone(UTC)
    warnings = []
    if depart < now_utc - timedelta(minutes=60):
        _invalid({"depart_at": "Departure cannot be more than 60 minutes in the past."})
    if depart < now_utc:
        depart = now_utc.replace(microsecond=0)
        warnings.append("The departure time had passed, so the trip is planned from now.")
    if depart > now_utc + timedelta(days=10):
        _invalid({"depart_at": "Departure cannot be more than 10 days ahead."})
    load = data.get("load_lb")
    if not isinstance(load, int) or isinstance(load, bool) or not 0 <= load <= 80_000:
        _invalid({"load_lb": "Load weight must be a whole number from 0 to 80,000 lb."})
    interval = data.get("interval_mi")
    if interval not in (10, 25, 50):
        _invalid({"interval_mi": "Sampling interval must be 10, 25 or 50 miles."})
    return TripRequest(origin, destination, depart, load, interval), warnings
