"""TomTom truck routing and geocoding clients."""

from __future__ import annotations

import math
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import requests
from django.core.cache import cache

from planner.domain.geo import cumulative_distances, haversine_m
from planner.domain.models import Place, RawRoute
from planner.errors import PlannerError

BASE_URL = "https://api.tomtom.com"
ROUTE_MESSAGE = "The routing service is unavailable right now. Please try again shortly."
NO_ROUTE_MESSAGE = "No truck route was found between these places."


def _error(code: str, message: str, retry: int | None = None) -> PlannerError:
    return PlannerError(code, message, retry)


def _normalise_progress(
    item: dict[str, Any], points: list[tuple[float, float]]
) -> tuple[tuple[float, float], ...]:
    summary = item.get("summary", {})
    length = float(summary.get("lengthInMeters") or 0)
    duration = float(summary.get("travelTimeInSeconds") or 0)
    cumulative = cumulative_distances(points)
    knots: list[tuple[float, float]] = []
    for knot in item.get("progress") or []:
        try:
            index = max(0, min(len(cumulative) - 1, int(knot.get("pointIndex", 0))))
            distance = knot.get("distanceInMeters")
            if distance is None:
                distance = cumulative[index]
            knots.append((float(distance), float(knot.get("travelTimeInSeconds", 0))))
        except (TypeError, ValueError):
            continue
    knots.sort(key=lambda pair: pair[0])
    filtered: list[tuple[float, float]] = []
    previous_time = -math.inf
    for distance, seconds in knots:
        if seconds >= previous_time:
            filtered.append((distance, seconds))
            previous_time = seconds
    if not filtered:
        return ((0.0, 0.0), (length, duration))
    filtered[0] = (0.0, 0.0)
    if abs(filtered[-1][0] - length) <= 1:
        filtered[-1] = (length, duration)
    else:
        filtered.append((length, duration))
    return tuple(filtered)


def _parse_route(item: dict[str, Any]) -> RawRoute:
    points: list[tuple[float, float]] = []
    for leg in item.get("legs", []):
        for point in leg.get("points", []):
            try:
                points.append((float(point["latitude"]), float(point["longitude"])))
            except (KeyError, TypeError, ValueError):
                pass
    summary = item.get("summary", {})
    return RawRoute(
        points=tuple(points),
        length_m=float(summary.get("lengthInMeters") or 0),
        duration_s=float(summary.get("travelTimeInSeconds") or 0),
        traffic_delay_s=float(summary.get("trafficDelayInSeconds") or 0),
        progress=_normalise_progress(item, points),
    )


def _route_url(origin: Place, destination: Place) -> str:
    path = f"{origin.lat:.5f},{origin.lon:.5f}:{destination.lat:.5f},{destination.lon:.5f}"
    return f"{BASE_URL}/routing/1/calculateRoute/{path}/json"


def _params(
    origin: Place,
    destination: Place,
    depart_at: datetime,
    load_lb: float,
    *,
    alternatives: int,
    now: datetime | None = None,
    **extra: Any,
) -> list[tuple[str, Any]]:
    gross_kg = round(min(load_lb + 35_000, 80_000) * 0.45359237)
    pairs: list[tuple[str, Any]] = [
        ("key", os.getenv("TOMTOM_API_KEY", "")),
        ("maxAlternatives", alternatives),
        ("travelMode", "truck"),
        ("vehicleCommercial", "true"),
        ("vehicleWeight", gross_kg),
        ("traffic", "true"),
        ("routeType", extra.pop("routeType", "fastest")),
        ("routeRepresentation", "polyline"),
        ("extendedRouteRepresentation", "travelTime"),
        ("extendedRouteRepresentation", "distance"),
    ]
    current = now or datetime.now(UTC)
    if depart_at.astimezone(UTC) - current.astimezone(UTC) >= timedelta(minutes=5):
        pairs.append(("departAt", depart_at.astimezone(UTC).isoformat()))
    pairs.extend(extra.items())
    return pairs


def _request_routes(
    origin: Place,
    destination: Place,
    depart_at: datetime,
    load_lb: float,
    *,
    alternatives: int,
    timeout: float,
    now: datetime | None = None,
    **extra: Any,
) -> list[RawRoute]:
    try:
        response = requests.get(
            _route_url(origin, destination),
            params=_params(
                origin, destination, depart_at, load_lb, alternatives=alternatives, now=now, **extra
            ),
            timeout=timeout,
        )
    except requests.Timeout as exc:
        raise _error("upstream_timeout", "A data provider took too long to answer.") from exc
    except requests.RequestException as exc:
        raise _error("routing_unavailable", ROUTE_MESSAGE) from exc
    try:
        body = response.json()
    except ValueError:
        body = {}
    detail = body.get("detailedError", {}) if isinstance(body, dict) else {}
    provider_code = detail.get("code")
    if provider_code in {"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"}:
        raise _error("no_route_found", NO_ROUTE_MESSAGE)
    if provider_code == "COMPUTE_TIME_LIMIT_EXCEEDED":
        raise _error("upstream_timeout", "A data provider took too long to answer.")
    if response.status_code == 429:
        raise _error(
            "routing_rate_limited", "The routing service is busy. Please try again in a minute.", 60
        )
    if response.status_code != 200:
        raise _error("routing_unavailable", ROUTE_MESSAGE)
    return [_parse_route(item) for item in body.get("routes", [])]


def _at_fraction(route: RawRoute, fraction: float) -> tuple[float, float]:
    points = list(route.points)
    if not points:
        return (0.0, 0.0)
    cumulative = cumulative_distances(points)
    target = route.length_m * fraction
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target:
            span = cumulative[index] - cumulative[index - 1]
            ratio = 0 if span == 0 else (target - cumulative[index - 1]) / span
            a, b = points[index - 1], points[index]
            return a[0] + (b[0] - a[0]) * ratio, a[1] + (b[1] - a[1]) * ratio
    return points[-1]


def _duplicate(first: RawRoute, second: RawRoute) -> bool:
    return (
        sum(
            haversine_m(_at_fraction(first, n / 20), _at_fraction(second, n / 20)) <= 1609.344
            for n in range(1, 20)
        )
        >= 18
    )


def fetch_routes(
    origin: Place,
    destination: Place,
    depart_at: datetime,
    load_lb: float,
    *,
    now: datetime | None = None,
) -> list[RawRoute]:
    """Fetch TomTom truck routes and add non-duplicate fallback routes."""
    gross_kg = round(min(load_lb + 35_000, 80_000) * 0.45359237)
    hour = depart_at.astimezone(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
    key = (
        f"route:{origin.lat:.4f},{origin.lon:.4f}:"
        f"{destination.lat:.4f},{destination.lon:.4f}:{hour}:{gross_kg}"
    )
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        routes = _request_routes(
            origin, destination, depart_at, load_lb, alternatives=2, timeout=30, now=now
        )
    except PlannerError as exc:
        if exc.code != "upstream_timeout":
            raise
        routes = _request_routes(
            origin, destination, depart_at, load_lb, alternatives=0, timeout=30, now=now
        )
    if len(routes) < 3:
        for options in ({"avoid": "tollRoads"}, {"routeType": "short"}, {"routeType": "eco"}):
            if len(routes) >= 3:
                break
            try:
                candidates = _request_routes(
                    origin,
                    destination,
                    depart_at,
                    load_lb,
                    alternatives=0,
                    timeout=15,
                    now=now,
                    **options,
                )
            except PlannerError:
                continue
            if candidates and not any(_duplicate(candidates[0], route) for route in routes):
                routes.append(candidates[0])
    if not routes:
        raise _error("no_route_found", NO_ROUTE_MESSAGE)
    cache.set(key, routes[:3], 600)
    return routes[:3]


def geocode_tomtom(query: str) -> list[Place]:
    """Resolve a search string through TomTom geocoding."""
    url = f"{BASE_URL}/search/2/geocode/{quote(query, safe='')}.json"
    try:
        response = requests.get(
            url,
            params={"key": os.getenv("TOMTOM_API_KEY", ""), "limit": 5, "countrySet": "US,CA,MX"},
            timeout=5,
        )
    except requests.RequestException as exc:
        raise _error(
            "geocoding_unavailable",
            "Place search is unavailable right now. Please try again shortly.",
        ) from exc
    if response.status_code != 200:
        raise _error(
            "geocoding_unavailable",
            "Place search is unavailable right now. Please try again shortly.",
        )
    places: list[Place] = []
    for result in response.json().get("results", []):
        address = result.get("address", {})
        position = result.get("position", {})
        label = str(address.get("freeformAddress") or "").strip()
        try:
            if label:
                places.append(Place(label, float(position["lat"]), float(position["lon"])))
        except (KeyError, TypeError, ValueError):
            continue
    return places
