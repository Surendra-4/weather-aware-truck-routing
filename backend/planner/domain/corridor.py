"""Build a bounded Web Mercator grid around route corridors."""

from __future__ import annotations

import math

from .constants import HEATMAP_BUFFER_MI, HEATMAP_MAX_CELLS, METERS_PER_MILE
from .geo import mercator_forward, mercator_inverse, simplify_indices


def corridor_grid(routes_points, start, hours: int = 48):
    """Return heatmap cells covering all route geometries."""
    size = 8_000.0
    projected_routes = [
        [mercator_forward(lat, lon) for lat, lon in points] for points in routes_points
    ]
    while True:
        cells = set()
        for route in projected_routes:
            if len(route) > 100:
                geographic = [mercator_inverse(x, y) for x, y in route]
                keep = simplify_indices(geographic, size / 4)
                route = [route[index] for index in keep]
            for a, b in zip(route, route[1:], strict=False):
                distance = math.hypot(b[0] - a[0], b[1] - a[1])
                count = max(1, math.ceil(distance / (size / 2)))
                for step in range(count + 1):
                    fraction = step / count
                    x = a[0] + (b[0] - a[0]) * fraction
                    y = a[1] + (b[1] - a[1]) * fraction
                    lat, _ = mercator_inverse(x, y)
                    buffer = max(
                        HEATMAP_BUFFER_MI
                        * METERS_PER_MILE
                        / max(0.01, math.cos(math.radians(lat))),
                        size,
                    )
                    ix, iy = math.floor(x / size), math.floor(y / size)
                    radius = math.ceil(buffer / size) + 1
                    for dx in range(-radius, radius + 1):
                        for dy in range(-radius, radius + 1):
                            cx, cy = (ix + dx + 0.5) * size, (iy + dy + 0.5) * size
                            if math.hypot(cx - x, cy - y) <= buffer:
                                cells.add((ix + dx, iy + dy))
        if len(cells) <= HEATMAP_MAX_CELLS:
            break
        size *= 1.2
    points = []
    for ix, iy in sorted(cells, key=lambda item: (item[1], item[0])):
        points.append(
            tuple(
                round(value, 3) for value in mercator_inverse((ix + 0.5) * size, (iy + 0.5) * size)
            )
        )
    return {"start": start, "hours": hours, "cell_size_m": size, "points": tuple(points)}


build_corridor_grid = corridor_grid
