"""TomTom truck routing and place search.

The API key travels in the query string, so a request URL must never reach a
log or an error message. Failures are raised as ``PlannerError`` with
``from None``: the ``requests`` exception they replace carries the full URL.
"""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import requests
from django.core.cache import cache

from planner.domain.checkpoints import floor_hour
from planner.domain.constants import (
    DEPART_AT_MIN_LEAD_MIN,
    DUPLICATE_MATCHES,
    DUPLICATE_SAMPLES,
    DUPLICATE_WITHIN_MI,
    MAX_ROUTES,
    ROUTE_CACHE_TTL_S,
    SUGGEST_COUNTRIES,
    SUGGEST_LIMIT,
)
from planner.domain.geo import cumulative_distances, haversine_m, position_at_distance
from planner.domain.models import Place, RawRoute
from planner.domain.units import gross_weight_lb, lb_to_kg, miles_to_meters
from planner.errors import PlannerError

logger = logging.getLogger(__name__)

BASE_URL = "https://api.tomtom.com"
MAIN_TIMEOUT_S = 30
FALLBACK_TIMEOUT_S = 15
SEARCH_TIMEOUT_S = 3
# More than are shown, because areas that cannot be driven to are dropped.
SEARCH_ASK_FOR = 10
# What is searched: places, addresses and streets. No shops or sights.
SEARCH_INDEXES = "Geo,PAD,Addr,Str"
# A country, a state or a county is a point in the middle of an area, not a destination.
NOT_DESTINATIONS = {
    "Country",
    "CountrySubdivision",
    "CountrySecondarySubdivision",
    "CountryTertiarySubdivision",
}
# Tried in this order, one route each, when TomTom returns fewer than three routes.
FALLBACK_OPTIONS: tuple[dict[str, str], ...] = (
    {"avoid": "tollRoads"},
    {"routeType": "short"},
    {"routeType": "eco"},
)
NO_ROUTE_CODES = {"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"}


def _api_key(error_code: str) -> str:
    """Return the TomTom key, or fail with a log line that says it is missing."""
    key = os.getenv("TOMTOM_API_KEY", "").strip()
    if not key:
        logger.error("TOMTOM_API_KEY is not set. Add it to .env to plan routes.")
        raise PlannerError(error_code)
    return key


def gross_weight_kg(load_lb: float) -> int:
    """Return the vehicle weight sent to TomTom: the loaded truck in whole kilograms."""
    return round(lb_to_kg(gross_weight_lb(load_lb)))


def _progress_knots(
    item: dict[str, Any], cumulative: list[float], length_m: float, duration_s: float
) -> tuple[tuple[float, float], ...]:
    """Turn TomTom's ``progress`` list into (metres, seconds) knots.

    ``cumulative`` is the geometry's own measured distance at each point. The
    result always starts at (0, 0) and ends at (length, duration). An entry
    without a distance takes it from the geometry, scaled to the route's length.
    Knots are sorted by distance and any whose time runs backwards is dropped.
    """
    # The geometry measures a little shorter or longer than the length TomTom
    # reports. Distances read off it are scaled so that its end is the route's end.
    scale = length_m / cumulative[-1] if cumulative[-1] else 1.0
    knots: list[tuple[float, float]] = []
    for entry in item.get("progress") or []:
        try:
            distance = entry.get("distanceInMeters")
            if distance is None:
                index = max(0, min(len(cumulative) - 1, int(entry["pointIndex"])))
                distance = cumulative[index] * scale
            knots.append((float(distance), float(entry["travelTimeInSeconds"])))
        except (KeyError, TypeError, ValueError):
            continue
    knots.sort()

    # Keep knots strictly inside the route whose time never runs backwards or
    # past the route's own duration, then close with the route's totals. A last
    # knot within a metre of the end is thereby replaced by (length, duration).
    ordered: list[tuple[float, float]] = [(0.0, 0.0)]
    for distance, seconds in knots:
        inside = 0 < distance < length_m - 1
        if inside and ordered[-1][1] <= seconds <= duration_s:
            ordered.append((distance, seconds))
    ordered.append((length_m, duration_s))
    return tuple(ordered)


def _parse_route(item: dict[str, Any]) -> RawRoute | None:
    """Read one TomTom route, or return None if it has no usable geometry."""
    points: list[tuple[float, float]] = []
    for leg in item.get("legs") or []:
        for point in leg.get("points") or []:
            try:
                points.append((float(point["latitude"]), float(point["longitude"])))
            except (KeyError, TypeError, ValueError):
                continue
    summary = item.get("summary") or {}
    length_m = float(summary.get("lengthInMeters") or 0)
    duration_s = float(summary.get("travelTimeInSeconds") or 0)
    if len(points) < 2 or length_m <= 0:
        return None
    cumulative = cumulative_distances(points)
    return RawRoute(
        points=tuple(points),
        length_m=length_m,
        duration_s=duration_s,
        traffic_delay_s=float(summary.get("trafficDelayInSeconds") or 0),
        progress=_progress_knots(item, cumulative, length_m, duration_s),
        cumulative=tuple(cumulative),
    )


def route_params(
    depart_at: datetime, load_lb: float, *, alternatives: int, now: datetime, **options: str
) -> list[tuple[str, Any]]:
    """Return the query parameters for a truck route request, without the key."""
    params: list[tuple[str, Any]] = [
        ("maxAlternatives", alternatives),
        ("travelMode", "truck"),
        ("vehicleCommercial", "true"),
        ("vehicleWeight", gross_weight_kg(load_lb)),
        ("traffic", "true"),
        ("routeType", options.pop("routeType", "fastest")),
        ("routeRepresentation", "polyline"),
        # A list of pairs keeps this repeated parameter.
        ("extendedRouteRepresentation", "distance"),
        ("extendedRouteRepresentation", "travelTime"),
    ]
    if depart_at - now >= timedelta(minutes=DEPART_AT_MIN_LEAD_MIN):
        params.append(("departAt", depart_at.astimezone(UTC).replace(microsecond=0).isoformat()))
    params.extend(options.items())
    return params


def _request_routes(
    origin: Place,
    destination: Place,
    depart_at: datetime,
    load_lb: float,
    *,
    alternatives: int,
    timeout: float,
    now: datetime,
    **options: str,
) -> list[RawRoute]:
    key = _api_key("routing_unavailable")
    path = f"{origin.lat:.5f},{origin.lon:.5f}:{destination.lat:.5f},{destination.lon:.5f}"
    params = [
        ("key", key),
        *route_params(depart_at, load_lb, alternatives=alternatives, now=now, **options),
    ]
    try:
        response = requests.get(
            f"{BASE_URL}/routing/1/calculateRoute/{path}/json", params=params, timeout=timeout
        )
    except requests.Timeout:
        raise PlannerError("upstream_timeout") from None
    except requests.RequestException:
        raise PlannerError("routing_unavailable") from None
    try:
        body = response.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    # TomTom's own error code decides the outcome whatever the HTTP status is.
    provider_code = (body.get("detailedError") or {}).get("code")
    if provider_code in NO_ROUTE_CODES:
        raise PlannerError("no_route_found")
    if provider_code == "COMPUTE_TIME_LIMIT_EXCEEDED":
        raise PlannerError("upstream_timeout")
    if response.status_code == 429:
        raise PlannerError("routing_rate_limited", retry_after_s=60)
    if response.status_code != 200:
        logger.warning("TomTom routing answered HTTP %s", response.status_code)
        raise PlannerError("routing_unavailable")
    parsed = [_parse_route(item) for item in body.get("routes") or []]
    routes = [route for route in parsed if route is not None]
    if not routes:
        # TomTom names a trip that has no route with an error code, handled
        # above. A 200 that holds no route is an answer that could not be read.
        logger.warning("TomTom routing answered 200 without readable routes")
        raise PlannerError("routing_unavailable")
    return routes


def is_duplicate(first: RawRoute, second: RawRoute) -> bool:
    """Return True if two routes follow practically the same roads.

    Positions are compared at 5%, 10%, ... 95% of each route's own length.
    """
    limit_m = miles_to_meters(DUPLICATE_WITHIN_MI)
    close = 0
    for step in range(1, DUPLICATE_SAMPLES + 1):
        share = step / (DUPLICATE_SAMPLES + 1)
        a, b = (
            position_at_distance(route.points, route.cumulative, route.cumulative[-1] * share)
            for route in (first, second)
        )
        close += haversine_m(a, b) <= limit_m
    return close >= DUPLICATE_MATCHES


def fetch_routes(
    origin: Place, destination: Place, depart_at: datetime, load_lb: float, *, now: datetime
) -> list[RawRoute]:
    """Return up to three distinct truck routes, best first.

    TomTom is asked for two alternatives. If that times out it is asked once
    more for a single route. While there are fewer than three, single routes are
    requested with other preferences and kept when they are not duplicates; a
    failed request of that kind is skipped and never fails the plan.
    """
    hour = floor_hour(depart_at.astimezone(UTC)).isoformat()
    key = (
        f"route:{origin.lat:.4f},{origin.lon:.4f}:{destination.lat:.4f},{destination.lon:.4f}"
        f":{hour}:{gross_weight_kg(load_lb)}"
    )
    cached = cache.get(key)
    if cached is not None:
        return cached

    request = (origin, destination, depart_at, load_lb)
    try:
        routes = _request_routes(
            *request, alternatives=MAX_ROUTES - 1, timeout=MAIN_TIMEOUT_S, now=now
        )
    except PlannerError as error:
        if error.code != "upstream_timeout":
            raise
        logger.warning("The TomTom route request timed out. Asking again for a single route.")
        routes = _request_routes(*request, alternatives=0, timeout=MAIN_TIMEOUT_S, now=now)

    for options in FALLBACK_OPTIONS:
        if len(routes) >= MAX_ROUTES:
            break
        try:
            candidates = _request_routes(
                *request, alternatives=0, timeout=FALLBACK_TIMEOUT_S, now=now, **options
            )
        except PlannerError as error:
            logger.warning("A TomTom fallback route request failed (%s) and is skipped", error.code)
            continue
        if not any(is_duplicate(candidates[0], route) for route in routes):
            routes.append(candidates[0])

    routes = routes[:MAX_ROUTES]
    cache.set(key, routes, ROUTE_CACHE_TTL_S)
    return routes


def suggest(query: str) -> list[Place]:
    """Return up to six places for text that may be half typed, best first.

    This is TomTom's search-as-you-type over places and addresses. It ranks a
    large town above a small one of a similar name, which is what a driver
    typing "chic" means.
    """
    key = _api_key("geocoding_unavailable")
    try:
        response = requests.get(
            f"{BASE_URL}/search/2/search/{quote(query, safe='')}.json",
            params={
                "key": key,
                "typeahead": "true",
                "limit": SEARCH_ASK_FOR,
                "countrySet": ",".join(SUGGEST_COUNTRIES),
                "idxSet": SEARCH_INDEXES,
            },
            timeout=SEARCH_TIMEOUT_S,
        )
        if response.status_code != 200:
            raise PlannerError("geocoding_unavailable")
        results = response.json().get("results") or []
    except (requests.RequestException, ValueError, AttributeError):
        raise PlannerError("geocoding_unavailable") from None

    places: list[Place] = []
    seen: set[str] = set()
    for result in results:
        if result.get("entityType") in NOT_DESTINATIONS:
            continue
        address = result.get("address") or {}
        label = str(address.get("freeformAddress") or "").strip()
        country = str(address.get("country") or "").strip()
        if label and country and not label.endswith(country):
            label = f"{label}, {country}"
        position = result.get("position") or {}
        try:
            if label and label not in seen:
                places.append(Place(label, float(position["lat"]), float(position["lon"])))
                seen.add(label)
        except (KeyError, TypeError, ValueError):
            continue
    return places[:SUGGEST_LIMIT]
