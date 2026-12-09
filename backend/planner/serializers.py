"""Validation of API input and conversion of results to JSON.

Rounding in responses: coordinates 5 decimals (heatmap points 3), miles 1,
wind and gust 1, rain and snow 3, average risk 3, severity 2, durations whole
seconds. Timestamps are UTC ISO-8601 ending in "Z" with whole seconds.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from planner.domain.constants import (
    ALLOWED_INTERVALS_MI,
    DEPART_PAST_GRACE_MIN,
    HEATMAP_HOURS,
    HEATMAP_MAX_CELLS,
    HEATMAP_START_AHEAD_DAYS,
    HEATMAP_START_PAST_GRACE_H,
    LABEL_MAX_CHARS,
    MAX_DEPART_AHEAD_DAYS,
    MAX_LOAD_LB,
    SAME_LOCATION_MI,
)
from planner.domain.geo import haversine_m
from planner.domain.models import (
    Checkpoint,
    HeatmapSeverity,
    Place,
    RiskLevel,
    RoutePlan,
    RoutesFound,
    Sampling,
    TripPlan,
    TripRequest,
)
from planner.domain.units import gross_weight_lb, miles_to_meters
from planner.errors import PlannerError

DEPARTURE_PASSED_WARNING = "The departure time had passed, so the trip is planned from now."


def _invalid(field: str, message: str) -> PlannerError:
    return PlannerError("invalid_request", details={field: message})


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_whole_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _timestamp(value: Any, field: str) -> datetime:
    """Parse an ISO-8601 time that carries a UTC offset or "Z", and return it in UTC."""
    if not isinstance(value, str):
        raise _invalid(field, "Enter a date and time with a UTC offset.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise _invalid(field, "Enter a valid date and time.") from None
    if parsed.utcoffset() is None:
        raise _invalid(field, "Include a UTC offset.")
    return parsed.astimezone(UTC)


def _load(value: Any) -> int:
    if not _is_whole_number(value) or not 0 <= value <= MAX_LOAD_LB:
        raise _invalid(
            "load_lb", f"Load weight must be a whole number from 0 to {MAX_LOAD_LB:,} lb."
        )
    return value


def _place(value: Any, field: str) -> Place:
    if not isinstance(value, dict):
        raise _invalid(field, "Enter a place.")
    label, lat, lon = value.get("label"), value.get("lat"), value.get("lon")
    details = {}
    if not isinstance(label, str) or not label.strip() or len(label) > LABEL_MAX_CHARS:
        details[f"{field}.label"] = f"Enter a place name of {LABEL_MAX_CHARS} characters or fewer."
    if not _is_number(lat) or not -90 <= lat <= 90:
        details[f"{field}.lat"] = "Latitude must be between -90 and 90."
    if not _is_number(lon) or not -180 <= lon <= 180:
        details[f"{field}.lon"] = "Longitude must be between -180 and 180."
    if details:
        raise PlannerError("invalid_request", details=details)
    return Place(label.strip(), float(lat), float(lon))


def validate_plan(data: Any, now: datetime) -> tuple[TripRequest, list[str]]:
    """Validate a plan request. Return the trip and any warnings about how it was read.

    A departure up to an hour in the past is planned from ``now`` with a warning.
    """
    if not isinstance(data, dict):
        raise _invalid("request", "Enter a JSON object.")
    origin = _place(data.get("origin"), "origin")
    destination = _place(data.get("destination"), "destination")
    apart_m = haversine_m((origin.lat, origin.lon), (destination.lat, destination.lon))
    if apart_m <= miles_to_meters(SAME_LOCATION_MI):
        raise PlannerError("same_location")

    now = now.astimezone(UTC)
    depart_at = _timestamp(data.get("depart_at"), "depart_at")
    warnings = []
    if depart_at < now - timedelta(minutes=DEPART_PAST_GRACE_MIN):
        raise _invalid(
            "depart_at",
            f"Departure cannot be more than {DEPART_PAST_GRACE_MIN} minutes in the past.",
        )
    if depart_at < now:
        depart_at = now.replace(microsecond=0)
        warnings.append(DEPARTURE_PASSED_WARNING)
    if depart_at > now + timedelta(days=MAX_DEPART_AHEAD_DAYS):
        raise _invalid(
            "depart_at", f"Departure cannot be more than {MAX_DEPART_AHEAD_DAYS} days ahead."
        )

    load_lb = _load(data.get("load_lb"))
    interval_mi = data.get("interval_mi")
    if not _is_whole_number(interval_mi) or interval_mi not in ALLOWED_INTERVALS_MI:
        choices = ", ".join(str(choice) for choice in ALLOWED_INTERVALS_MI[:-1])
        raise _invalid(
            "interval_mi",
            f"Sampling interval must be {choices} or {ALLOWED_INTERVALS_MI[-1]} miles.",
        )
    return TripRequest(origin, destination, depart_at, load_lb, interval_mi), warnings


def validate_heatmap(data: Any, now: datetime) -> tuple[datetime, int, list[tuple[float, float]]]:
    """Validate a heatmap request. Return its start hour, load and grid points."""
    if not isinstance(data, dict):
        raise _invalid("request", "Enter a JSON object.")
    now = now.astimezone(UTC)
    start = _timestamp(data.get("start"), "start")
    if start.minute or start.second or start.microsecond:
        raise _invalid("start", "Start must be on the hour.")
    earliest = now - timedelta(hours=HEATMAP_START_PAST_GRACE_H)
    latest = now + timedelta(days=HEATMAP_START_AHEAD_DAYS)
    if not earliest <= start <= latest:
        raise _invalid("start", "Start is outside the supported forecast window.")
    if data.get("hours") != HEATMAP_HOURS:
        raise _invalid("hours", f"Hours must be {HEATMAP_HOURS}.")
    load_lb = _load(data.get("load_lb"))

    points = data.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= HEATMAP_MAX_CELLS:
        raise _invalid("points", f"Provide between 1 and {HEATMAP_MAX_CELLS} points.")
    grid = []
    for point in points:
        in_range = (
            isinstance(point, list)
            and len(point) == 2
            and _is_number(point[0])
            and _is_number(point[1])
            and -90 <= point[0] <= 90
            and -180 <= point[1] <= 180
        )
        if not in_range:
            raise _invalid("points", "Each point must be [latitude, longitude] in range.")
        grid.append((float(point[0]), float(point[1])))
    return start, load_lb, grid


# ---- results to JSON ----


def iso(value: datetime) -> str:
    """Format a time as UTC ISO-8601 with whole seconds and a trailing "Z"."""
    return value.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _place_json(place: Place) -> dict:
    return {"label": place.label, "lat": round(place.lat, 5), "lon": round(place.lon, 5)}


def _checkpoint_json(checkpoint: Checkpoint) -> dict:
    weather, risk = checkpoint.weather, checkpoint.risk
    return {
        "index": checkpoint.index,
        "mile": round(checkpoint.mile, 1),
        "lat": round(checkpoint.lat, 5),
        "lon": round(checkpoint.lon, 5),
        "eta": iso(checkpoint.eta),
        "weather": {
            "wind_mph": round(weather.wind_mph, 1),
            "gust_mph": round(weather.gust_mph, 1),
            "effective_wind_mph": round(weather.effective_wind_mph, 1),
            "rain_in_hr": round(weather.rain_in_hr, 3),
            "snow_in_hr": round(weather.snow_in_hr, 3),
        },
        "risk": {
            "level": risk.level.value,
            "score": risk.level.score,
            "wind_level": risk.wind_level.value,
            "rain_level": risk.rain_level.value,
            "snow_level": risk.snow_level.value,
            "load_rule": risk.load_rule,
        },
    }


def _route_json(route: RoutePlan) -> dict:
    summary = route.summary
    return {
        "id": route.id,
        "rank": route.rank,
        "recommended": route.recommended,
        "distance_mi": round(route.distance_mi, 1),
        "duration_s": round(route.duration_s),
        "arrive_at": iso(route.arrive_at),
        "traffic_delay_s": round(route.traffic_delay_s),
        "bbox": [round(value, 5) for value in route.bbox],
        "summary": {
            "miles_by_level": {
                level.value: round(summary.miles_by_level[level.value], 1) for level in RiskLevel
            },
            "average_risk": round(summary.average_risk, 3),
            "worst_level": summary.worst_level.value,
            "max_wind_mph": round(summary.max_wind_mph, 1),
            "max_gust_mph": round(summary.max_gust_mph, 1),
            "max_rain_in_hr": round(summary.max_rain_in_hr, 3),
            "max_snow_in_hr": round(summary.max_snow_in_hr, 3),
        },
        "segments": [
            {
                "level": segment.level.value,
                "from_mi": round(segment.from_mi, 1),
                "to_mi": round(segment.to_mi, 1),
                "coordinates": [[round(lon, 5), round(lat, 5)] for lon, lat in segment.coordinates],
            }
            for segment in route.segments
        ],
        "checkpoints": [_checkpoint_json(checkpoint) for checkpoint in route.checkpoints],
    }


def sampling_reason(sampling: Sampling) -> str | None:
    """Return the sentence that tells the driver why their interval was not used."""
    if not sampling.adjusted:
        return None
    return (
        f"This trip's route options total {round(sampling.total_route_mi):,} miles, so weather "
        f"is sampled every {sampling.interval_mi} miles instead of "
        f"{sampling.requested_interval_mi}. The free weather service limits how many points "
        "one trip can use."
    )


def plan_json(plan: TripPlan) -> dict:
    """Return the body of a successful ``POST /api/plan`` response."""
    trip, sampling, recommendation = plan.trip, plan.sampling, plan.recommendation
    return {
        "trip": {
            "origin": _place_json(trip.origin),
            "destination": _place_json(trip.destination),
            "depart_at": iso(trip.depart_at),
            "load_lb": trip.load_lb,
            "gross_weight_lb": gross_weight_lb(trip.load_lb),
        },
        "sampling": {
            "requested_interval_mi": sampling.requested_interval_mi,
            "interval_mi": sampling.interval_mi,
            "adjusted": sampling.adjusted,
            "reason": sampling_reason(sampling),
        },
        "routes": [_route_json(route) for route in plan.routes],
        "recommendation": {
            "route_id": recommendation.route_id,
            "status": recommendation.status,
            "decided_by": recommendation.decided_by,
            "headline": recommendation.headline,
            "reasons": list(recommendation.reasons),
        },
        "heatmap": {
            "start": iso(plan.heatmap.start),
            "hours": plan.heatmap.hours,
            "cell_size_m": round(plan.heatmap.cell_size_m),
            "points": [[round(lat, 3), round(lon, 3)] for lat, lon in plan.heatmap.points],
        },
        "warnings": list(plan.warnings),
    }


def routes_found_json(found: RoutesFound) -> dict:
    """Return the first line of a streamed plan: the routes, before their weather is known."""
    return {
        "routes": [
            {
                "id": route.id,
                "distance_mi": round(route.distance_mi, 1),
                "duration_s": round(route.duration_s),
                "bbox": [round(value, 5) for value in route.bbox],
                "coordinates": [[round(lon, 5), round(lat, 5)] for lat, lon in route.line],
            }
            for route in found.routes
        ],
        "checkpoints": found.checkpoints,
        "forecast_start": iso(found.forecast_start),
    }


def heatmap_json(result: HeatmapSeverity) -> dict:
    """Return the body of a successful ``POST /api/heatmap`` response."""
    return {
        "start": iso(result.start),
        "hours": result.hours,
        "times": [iso(time) for time in result.times],
        "severity": [list(row) for row in result.severity],
    }


def suggest_json(query: str, source: str, places: Sequence[Place]) -> dict:
    """Return the body of a successful ``GET /api/geocode/suggest`` response."""
    return {
        "query": query,
        "source": source,
        "results": [_place_json(place) for place in places],
    }
