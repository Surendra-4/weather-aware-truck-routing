"""Geodesic and projection helpers for route geometry."""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000.0
WEB_MERCATOR_RADIUS_M = 6_378_137.0


def haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Return the great-circle distance between latitude/longitude points."""
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def cumulative_distances(
    points: list[tuple[float, float]] | tuple[tuple[float, float], ...],
) -> list[float]:
    """Return cumulative great-circle distances for a polyline."""
    result = [0.0]
    for previous, point in zip(points, points[1:], strict=False):
        result.append(result[-1] + haversine_m(previous, point))
    return result


def position_at_distance(points, cumulative, distance_m: float) -> tuple[float, float]:
    """Interpolate a latitude/longitude position at a cumulative distance."""
    if not points:
        raise ValueError("empty geometry")
    if distance_m <= 0:
        return points[0]
    if distance_m >= cumulative[-1]:
        return points[-1]
    for i in range(1, len(cumulative)):
        if cumulative[i] >= distance_m:
            span = cumulative[i] - cumulative[i - 1]
            fraction = 0 if span == 0 else (distance_m - cumulative[i - 1]) / span
            lat = points[i - 1][0] + (points[i][0] - points[i - 1][0]) * fraction
            lon = points[i - 1][1] + (points[i][1] - points[i - 1][1]) * fraction
            return lat, lon
    return points[-1]


def _perpendicular_distance(point, start, end) -> float:
    """Distance from a projected point to a projected line segment."""
    x, y = point
    x1, y1 = start
    x2, y2 = end
    dx, dy = x2 - x1, y2 - y1
    if dx == dy == 0:
        return math.hypot(x - x1, y - y1)
    t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def simplify_indices(points: list[tuple[float, float]], tolerance_m: float) -> list[int]:
    """Return kept indices using iterative Douglas–Peucker simplification."""
    if len(points) <= 2:
        return list(range(len(points)))
    mean_lat = math.radians(sum(p[0] for p in points) / len(points))
    projected = [
        (
            EARTH_RADIUS_M * math.radians(lon) * math.cos(mean_lat),
            EARTH_RADIUS_M * math.radians(lat),
        )
        for lat, lon in points
    ]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        max_distance = tolerance_m
        index = None
        for i in range(start + 1, end):
            distance = _perpendicular_distance(projected[i], projected[start], projected[end])
            if distance > max_distance:
                max_distance = distance
                index = i
        if index is not None:
            keep.add(index)
            stack.append((start, index))
            stack.append((index, end))
    return sorted(keep)


def mercator_forward(lat: float, lon: float) -> tuple[float, float]:
    """Project latitude/longitude to Web Mercator metres."""
    lat = max(-85.05112878, min(85.05112878, lat))
    return WEB_MERCATOR_RADIUS_M * math.radians(lon), WEB_MERCATOR_RADIUS_M * math.log(
        math.tan(math.pi / 4 + math.radians(lat) / 2)
    )


def mercator_inverse(x: float, y: float) -> tuple[float, float]:
    """Convert Web Mercator metres to latitude/longitude."""
    lon = math.degrees(x / WEB_MERCATOR_RADIUS_M)
    lat = math.degrees(2 * math.atan(math.exp(y / WEB_MERCATOR_RADIUS_M)) - math.pi / 2)
    return lat, lon


def bbox(
    points: list[tuple[float, float]] | tuple[tuple[float, float], ...],
) -> tuple[float, float, float, float]:
    """Return west, south, east, north for latitude/longitude points."""
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    return min(lons), min(lats), max(lons), max(lats)


# Descriptive aliases used by service code and tests.
haversine_distance_m = haversine_m
cumulative_distance_m = cumulative_distances
douglas_peucker_indices = simplify_indices
web_mercator_forward = mercator_forward
web_mercator_inverse = mercator_inverse
