"""The grid of heatmap cells that covers the corridor around a plan's routes."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .constants import (
    HEATMAP_BUFFER_MI,
    HEATMAP_CELL_GROWTH,
    HEATMAP_MAX_CELLS,
    HEATMAP_START_CELL_M,
    METERS_PER_MILE,
)
from .geo import WEB_MERCATOR_RADIUS_M, Point, mercator_forward, mercator_inverse

_BUFFER_GROUND_M = HEATMAP_BUFFER_MI * METERS_PER_MILE


def _samples(line: Sequence[tuple[float, float]], spacing: float):
    """Yield points along a projected line, no more than ``spacing`` apart along it."""
    if not line:
        return
    yield line[0]
    since_last = 0.0
    for (x1, y1), (x2, y2) in zip(line, line[1:], strict=False):
        length = math.hypot(x2 - x1, y2 - y1)
        walked = 0.0
        while since_last + (length - walked) >= spacing:
            walked += spacing - since_last
            share = walked / length
            yield x1 + (x2 - x1) * share, y1 + (y2 - y1) * share
            since_last = 0.0
        since_last += length - walked
    if since_last > 0:
        yield line[-1]


def _cells(lines: Sequence[Sequence[tuple[float, float]]], size: float) -> list[tuple[int, int]]:
    """Return the (column, row) of every cell whose centre is within the buffer of a route.

    Cell (ix, iy) covers x from ix*size to (ix+1)*size, and likewise for y. The
    buffer is 30 ground miles, which in Web Mercator metres grows with latitude
    by 1 / cos(latitude) = cosh(y / R), and is never smaller than one cell, so
    the cell under a sample is always included.

    For each sample the covered cells are found a row at a time as one run of
    columns, and the runs are merged per row at the end.
    """
    runs: dict[int, list[tuple[int, int]]] = {}
    for line in lines:
        for x, y in _samples(line, size / 2):
            reach = max(_BUFFER_GROUND_M * math.cosh(y / WEB_MERCATOR_RADIUS_M), size)
            first_row = math.ceil((y - reach) / size - 0.5)
            last_row = math.floor((y + reach) / size - 0.5)
            for row in range(first_row, last_row + 1):
                dy = (row + 0.5) * size - y
                half = math.sqrt(max(0.0, reach * reach - dy * dy))
                first = math.ceil((x - half) / size - 0.5)
                last = math.floor((x + half) / size - 0.5)
                if first <= last:
                    runs.setdefault(row, []).append((first, last))

    cells = []
    for row in sorted(runs):
        end = None
        for first, last in sorted(runs[row]):
            start = first if end is None else max(first, end + 1)
            cells.extend((column, row) for column in range(start, last + 1))
            end = last if end is None else max(end, last)
    return cells


def _fewest_cells(lines: Sequence[Sequence[tuple[float, float]]], size: float) -> int:
    """Return a number of cells the corridor certainly needs at a cell size, without counting them.

    A route is one unbroken line, so it crosses the centre line of every column
    of cells between its west and east ends. Samples are half a cell apart, so
    one lies within a quarter of a cell of each crossing, and the buffer around
    it covers every cell centre of that column within ``reach - size / 4`` of
    the crossing. The same holds for rows between its south and north ends. One
    column or row is taken off each count, so that rounding at a cell's edge
    can never make this larger than the real count.
    """
    reach = max(_BUFFER_GROUND_M, size)
    across = math.floor(2 * (reach - size / 4) / size) - 1
    fewest = 0
    for line in lines:
        if not line:
            continue
        xs = [x for x, _ in line]
        ys = [y for _, y in line]
        longest = max(max(xs) - min(xs), max(ys) - min(ys))
        fewest = max(fewest, (math.floor(longest / size) - 1) * across)
    return fewest


def corridor_grid(
    routes_points: Sequence[Sequence[Point]], max_cells: int = HEATMAP_MAX_CELLS
) -> tuple[float, tuple[Point, ...]]:
    """Return the cell size in Web Mercator metres and the centre of every cell.

    The grid is square in Web Mercator, so cells look the same size on the map
    at every latitude. The cell size starts at 8 km and grows by a fifth until
    the corridor needs no more than ``max_cells`` cells. Centres are returned as
    (latitude, longitude) rounded to 3 decimals, ordered south to north and
    then west to east.
    """
    lines = [[mercator_forward(lat, lon) for lat, lon in points] for points in routes_points]
    size = float(HEATMAP_START_CELL_M)
    # Counting the cells of a long trip at the smallest sizes is most of the
    # work and always ends in "too many". Those sizes are passed over when the
    # trip's length alone shows it.
    while _fewest_cells(lines, size) > max_cells:
        size *= HEATMAP_CELL_GROWTH
    cells = _cells(lines, size)
    while len(cells) > max_cells:
        size *= HEATMAP_CELL_GROWTH
        cells = _cells(lines, size)
    centres = tuple(
        tuple(
            round(value, 3) for value in mercator_inverse((column + 0.5) * size, (row + 0.5) * size)
        )
        for column, row in cells
    )
    return size, centres
