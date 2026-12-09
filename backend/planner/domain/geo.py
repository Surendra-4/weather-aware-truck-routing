"""Distances, positions along a line, line simplification and map projection."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence

EARTH_RADIUS_M = 6_371_000.0
WEB_MERCATOR_RADIUS_M = 6_378_137.0
MAX_MERCATOR_LAT = 85.05112878

Point = tuple[float, float]  # (latitude, longitude) in degrees


def haversine_m(a: Point, b: Point) -> float:
    """Return the great-circle distance in metres between two points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def cumulative_distances(points: Sequence[Point]) -> list[float]:
    """Return the distance in metres from the first point to each point along the line.

    Each step is ``haversine_m`` written out, so that a point is converted to
    radians once instead of once for each of the two steps it belongs to. A
    route has tens of thousands of points, and this is the slowest loop of a plan.
    """
    result = [0.0]
    if not points:
        return result
    radians, sin, cos, asin, sqrt = math.radians, math.sin, math.cos, math.asin, math.sqrt
    diameter = 2 * EARTH_RADIUS_M
    total = 0.0
    lat1, lon1 = radians(points[0][0]), radians(points[0][1])
    cos1 = cos(lat1)
    for point in points[1:]:
        lat2, lon2 = radians(point[0]), radians(point[1])
        cos2 = cos(lat2)
        h = sin((lat2 - lat1) / 2) ** 2 + cos1 * cos2 * sin((lon2 - lon1) / 2) ** 2
        total += diameter * asin(min(1.0, sqrt(h)))
        result.append(total)
        lat1, lon1, cos1 = lat2, lon2, cos2
    return result


def position_at_distance(
    points: Sequence[Point], cumulative: Sequence[float], distance_m: float
) -> Point:
    """Return the position a given distance along a line.

    ``cumulative`` is the result of ``cumulative_distances(points)``. Latitude and
    longitude are interpolated linearly inside the segment that holds the distance.
    """
    if not points:
        raise ValueError("empty geometry")
    if distance_m <= 0:
        return points[0]
    if distance_m >= cumulative[-1]:
        return points[-1]
    index = bisect_left(cumulative, distance_m)
    span = cumulative[index] - cumulative[index - 1]
    share = 0.0 if span == 0 else (distance_m - cumulative[index - 1]) / span
    before, after = points[index - 1], points[index]
    return (
        before[0] + (after[0] - before[0]) * share,
        before[1] + (after[1] - before[1]) * share,
    )


def simplify_indices(points: Sequence[Point], tolerance_m: float) -> list[int]:
    """Return the indices Douglas–Peucker keeps for a tolerance in metres.

    Distances are measured on a flat projection around the line's mean latitude.
    The search uses an explicit stack, so a long route cannot hit the recursion limit.
    """
    count = len(points)
    if count <= 2:
        return list(range(count))
    mean_lat = math.radians(sum(point[0] for point in points) / count)
    x_scale = EARTH_RADIUS_M * math.cos(mean_lat) * math.pi / 180
    y_scale = EARTH_RADIUS_M * math.pi / 180
    xs = [point[1] * x_scale for point in points]
    ys = [point[0] * y_scale for point in points]

    keep = bytearray(count)
    keep[0] = keep[-1] = 1
    limit = tolerance_m * tolerance_m
    stack = [(0, count - 1)]
    while stack:
        start, end = stack.pop()
        if end - start < 2:
            continue
        x1, y1 = xs[start], ys[start]
        dx, dy = xs[end] - x1, ys[end] - y1
        length_sq = dx * dx + dy * dy
        farthest_sq = limit
        farthest = -1
        for i in range(start + 1, end):
            px, py = xs[i] - x1, ys[i] - y1
            # Squared distance from the point to the segment start-end.
            along = 0.0 if length_sq == 0 else (px * dx + py * dy) / length_sq
            if along <= 0:
                distance_sq = px * px + py * py
            elif along >= 1:
                ex, ey = px - dx, py - dy
                distance_sq = ex * ex + ey * ey
            else:
                cross = px * dy - py * dx
                distance_sq = cross * cross / length_sq
            if distance_sq > farthest_sq:
                farthest_sq = distance_sq
                farthest = i
        if farthest >= 0:
            keep[farthest] = 1
            stack.append((start, farthest))
            stack.append((farthest, end))
    return [i for i in range(count) if keep[i]]


def simplify_to_limit(
    points: Sequence[Point], max_points: int, start_tolerance_m: float
) -> list[int]:
    """Return kept indices for a line simplified to at most ``max_points`` points.

    The tolerance starts at ``start_tolerance_m`` and doubles until the result
    fits. Each further pass simplifies the previous result, which is far quicker
    than starting again from the full line and stays within the doubled tolerance.
    """
    tolerance = start_tolerance_m
    kept = simplify_indices(points, tolerance)
    while len(kept) > max(2, max_points):
        tolerance *= 2
        subset = [points[i] for i in kept]
        kept = [kept[i] for i in simplify_indices(subset, tolerance)]
    return kept


def mercator_forward(lat: float, lon: float) -> tuple[float, float]:
    """Project latitude and longitude to Web Mercator metres (x, y)."""
    lat = max(-MAX_MERCATOR_LAT, min(MAX_MERCATOR_LAT, lat))
    x = WEB_MERCATOR_RADIUS_M * math.radians(lon)
    y = WEB_MERCATOR_RADIUS_M * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return x, y


def mercator_inverse(x: float, y: float) -> Point:
    """Convert Web Mercator metres back to (latitude, longitude)."""
    lon = math.degrees(x / WEB_MERCATOR_RADIUS_M)
    lat = math.degrees(2 * math.atan(math.exp(y / WEB_MERCATOR_RADIUS_M)) - math.pi / 2)
    return lat, lon


def bbox(points: Sequence[Point]) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) of a set of points."""
    lats = [point[0] for point in points]
    lons = [point[1] for point in points]
    return min(lons), min(lats), max(lons), max(lats)
