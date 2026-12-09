"""The grid of heatmap cells around a plan's routes (PLAN.md M2.7, rules in 6.9)."""

import math
import time

import pytest

from planner.domain import corridor
from planner.domain.constants import HEATMAP_CELL_GROWTH, HEATMAP_MAX_CELLS, HEATMAP_START_CELL_M
from planner.domain.corridor import corridor_grid
from planner.domain.geo import haversine_m, mercator_forward
from planner.domain.units import meters_to_miles

MILES_PER_DEGREE = 69.093


def _eastward_line(miles: float, count: int, lat: float = 40.0, lon: float = -100.0, bow=0.0):
    """Return a route of ``count`` points heading east for about ``miles`` miles.

    With ``bow`` the route swings north by that many degrees in the middle.
    """
    degrees = miles / (MILES_PER_DEGREE * math.cos(math.radians(lat)))
    return [
        (lat + bow * math.sin(math.pi * step / (count - 1)), lon + degrees * step / (count - 1))
        for step in range(count)
    ]


def _cells(size: float, centres) -> list[tuple[int, int]]:
    """Return the (row, column) of the cell each centre falls in."""
    cells = []
    for lat, lon in centres:
        x, y = mercator_forward(lat, lon)
        cells.append((math.floor(y / size), math.floor(x / size)))
    return cells


def _nearest_m(point, others) -> float:
    """Return the distance in Web Mercator metres from a point to the nearest of the others."""
    x, y = mercator_forward(*point)
    return min(math.hypot(x - ox, y - oy) for ox, oy in others)


# ---- size of the grid ----


def test_a_300_mile_route_gives_at_most_150_cells_when_150_are_allowed():
    size, centres = corridor_grid([_eastward_line(300, 300)], 150)

    assert 1 <= len(centres) <= 150
    assert size > 8_000


def test_the_default_limit_is_150_cells():
    _, centres = corridor_grid([_eastward_line(300, 300)])

    assert HEATMAP_MAX_CELLS == 150
    assert 1 <= len(centres) <= 150


@pytest.mark.parametrize("max_cells", [150, 187, 250, 400])
def test_the_grid_never_has_more_cells_than_allowed(max_cells):
    routes = [_eastward_line(1_000, 1_000, lat=38.0 + 2 * index) for index in range(3)]

    _, centres = corridor_grid(routes, max_cells)

    assert 1 <= len(centres) <= max_cells


def test_fewer_allowed_cells_means_larger_cells():
    route = [_eastward_line(1_000, 1_000)]

    coarse, _ = corridor_grid(route, 150)
    fine, _ = corridor_grid(route, 400)

    assert coarse > fine


def test_a_2500_mile_route_gets_larger_cells_than_a_300_mile_route():
    short, _ = corridor_grid([_eastward_line(300, 300)], 150)
    long, _ = corridor_grid([_eastward_line(2_500, 2_500, lon=-122.0)], 150)

    assert long > short


def test_cell_size_starts_at_8_km_and_grows_by_a_fifth_at_a_time():
    for miles in (5, 300, 2_500):
        size, _ = corridor_grid([_eastward_line(miles, 500, lon=-122.0)])

        steps = math.log(size / 8_000, 1.2)

        assert steps == pytest.approx(round(steps), abs=1e-6)
        assert round(steps) >= 0


def test_a_short_route_keeps_the_starting_8_km_cells():
    size, centres = corridor_grid([_eastward_line(5, 50)], 400)

    assert size == 8_000
    assert len(centres) <= 400


# ---- which cells are in the grid ----


@pytest.mark.parametrize("max_cells", [150, 400])
def test_every_route_point_is_within_one_cell_width_of_a_cell_centre(max_cells):
    route = _eastward_line(300, 300, bow=0.8)

    size, centres = corridor_grid([route], max_cells)

    projected = [mercator_forward(lat, lon) for lat, lon in centres]
    assert max(_nearest_m(point, projected) for point in route) < size


def test_centres_are_the_middles_of_grid_cells():
    size, centres = corridor_grid([_eastward_line(300, 300)])

    for lat, lon in centres:
        x, y = mercator_forward(lat, lon)
        # Centres are rounded to 3 decimals (about 100 m), cells are kilometres wide.
        assert (x / size) % 1 == pytest.approx(0.5, abs=0.02)
        assert (y / size) % 1 == pytest.approx(0.5, abs=0.02)


def test_centres_are_rounded_to_3_decimals():
    _, centres = corridor_grid([_eastward_line(300, 300)])

    assert all(
        lat == round(lat, 3) and lon == round(lon, 3) and -90 <= lat <= 90 and -180 <= lon <= 180
        for lat, lon in centres
    )


def test_the_corridor_reaches_30_miles_from_the_route_and_no_further():
    route = _eastward_line(5, 60)

    # Enough cells are allowed for this short route to keep the starting 8 km size.
    size, centres = corridor_grid([route], 400)

    assert size == 8_000
    farthest_mi = max(
        meters_to_miles(min(haversine_m(centre, point) for point in route)) for centre in centres
    )
    # Cells are about 3.8 miles wide here, so the outermost centres sit between
    # 26 and 30 miles out. The half mile allows for the 3-decimal rounding and
    # for the buffer being measured in Web Mercator.
    assert 26 <= farthest_mi <= 30.5


def test_cells_cover_both_sides_of_the_route():
    route = _eastward_line(300, 300)

    _, centres = corridor_grid([route], 400)

    assert min(lat for lat, _ in centres) < 40.0 - 0.3
    assert max(lat for lat, _ in centres) > 40.0 + 0.3
    assert min(lon for _, lon in centres) < route[0][1]
    assert max(lon for _, lon in centres) > route[-1][1]


# ---- order ----


def test_cells_are_ordered_south_to_north_then_west_to_east():
    size, centres = corridor_grid([_eastward_line(300, 300, bow=0.8)])

    cells = _cells(size, centres)

    assert cells == sorted(cells)
    assert len(set(cells)) == len(cells)


def test_the_same_routes_give_the_same_grid_in_the_same_order():
    routes = [_eastward_line(700, 700, lat=39.0), _eastward_line(700, 700, lat=41.0, bow=1.0)]

    assert corridor_grid(routes) == corridor_grid(routes)


# ---- several routes ----


def test_the_grid_covers_every_route_of_the_plan():
    routes = [_eastward_line(300, 300, lat=38.0), _eastward_line(300, 300, lat=43.0)]

    size, centres = corridor_grid(routes)

    projected = [mercator_forward(lat, lon) for lat, lon in centres]
    for route in routes:
        assert max(_nearest_m(point, projected) for point in route[::10]) < size


def test_routes_that_overlap_do_not_repeat_cells():
    route = _eastward_line(300, 300)

    alone = corridor_grid([route])
    twice = corridor_grid([route, route])

    assert twice == alone
    assert len(set(alone[1])) == len(alone[1])


# ---- sizes passed over without counting ----

_SHAPES = [
    [_eastward_line(5, 50)],
    [_eastward_line(300, 300, bow=0.8)],
    [_eastward_line(1_000, 1_000, lat=38.0 + 2 * index) for index in range(3)],
    [_eastward_line(2_800, 4_000, lat=36.0, lon=-122.0, bow=3.0)],
    # North to south, and one that doubles back on itself.
    [[(48.0 - 0.01 * step, -100.0) for step in range(1_500)]],
    [_eastward_line(600, 600) + _eastward_line(600, 600)[::-1]],
]


@pytest.mark.parametrize("routes", _SHAPES)
def test_the_quick_estimate_never_exceeds_the_real_number_of_cells(routes):
    lines = [[mercator_forward(lat, lon) for lat, lon in points] for points in routes]

    size = float(HEATMAP_START_CELL_M)
    for _ in range(24):
        assert corridor._fewest_cells(lines, size) <= len(corridor._cells(lines, size))
        size *= HEATMAP_CELL_GROWTH


@pytest.mark.parametrize("routes", _SHAPES)
@pytest.mark.parametrize("max_cells", [150, 400])
def test_passing_over_sizes_gives_the_grid_that_counting_every_size_gives(routes, max_cells):
    lines = [[mercator_forward(lat, lon) for lat, lon in points] for points in routes]
    size = float(HEATMAP_START_CELL_M)
    while len(corridor._cells(lines, size)) > max_cells:
        size *= HEATMAP_CELL_GROWTH

    found, centres = corridor_grid(routes, max_cells)

    assert found == size
    assert len(centres) == len(corridor._cells(lines, size))


def test_a_long_trip_starts_counting_well_above_the_smallest_size(monkeypatch):
    counted = []
    real_cells = corridor._cells
    monkeypatch.setattr(
        corridor, "_cells", lambda lines, size: counted.append(size) or real_cells(lines, size)
    )

    corridor_grid([_eastward_line(2_800, 4_000, lat=36.0, lon=-122.0)])

    assert counted[0] > 3 * HEATMAP_START_CELL_M


# ---- speed ----


def test_three_routes_of_3000_points_take_under_half_a_second():
    routes = [_eastward_line(1_000, 3_000, lat=37.0 + 2 * index, bow=1.0) for index in range(3)]

    started = time.perf_counter()
    _, centres = corridor_grid(routes, 150)
    elapsed = time.perf_counter() - started

    assert 1 <= len(centres) <= 150
    assert elapsed < 0.5
