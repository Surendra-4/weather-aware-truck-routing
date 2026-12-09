"""Distances, positions on a line, line simplification and Web Mercator (PLAN.md M2.2)."""

import math
import random

import pytest

from planner.domain.geo import (
    EARTH_RADIUS_M,
    bbox,
    cumulative_distances,
    haversine_m,
    mercator_forward,
    mercator_inverse,
    position_at_distance,
    simplify_indices,
    simplify_to_limit,
)
from planner.domain.units import meters_to_miles


def _flat(points):
    """Project points to flat metres around their mean latitude (PLAN.md 6.6)."""
    mean_lat = math.radians(sum(lat for lat, _ in points) / len(points))
    return [
        (
            EARTH_RADIUS_M * math.radians(lon) * math.cos(mean_lat),
            EARTH_RADIUS_M * math.radians(lat),
        )
        for lat, lon in points
    ]


def _distance_to_segment(point, start, end) -> float:
    """Return the distance in metres from a flat point to the segment start-end."""
    (px, py), (x1, y1), (x2, y2) = point, start, end
    dx, dy = x2 - x1, y2 - y1
    length_sq = dx * dx + dy * dy
    share = 0.0 if length_sq == 0 else ((px - x1) * dx + (py - y1) * dy) / length_sq
    share = max(0.0, min(1.0, share))
    return math.hypot(px - (x1 + share * dx), py - (y1 + share * dy))


def _farthest_dropped_m(points, kept) -> float:
    """Return how far the farthest dropped point is from the simplified line."""
    flat = _flat(points)
    farthest = 0.0
    for before, after in zip(kept, kept[1:], strict=False):
        for index in range(before + 1, after):
            farthest = max(farthest, _distance_to_segment(flat[index], flat[before], flat[after]))
    return farthest


def _noisy_line(count: int, noise_m: float, seed: int = 7):
    """Return a west-to-east line at 40°N whose points are pushed off it at random."""
    rng = random.Random(seed)
    metres_per_degree = EARTH_RADIUS_M * math.pi / 180
    points = []
    for index in range(count):
        offset = rng.uniform(-noise_m, noise_m) / metres_per_degree
        points.append((40.0 + offset, -100.0 + 5.0 * index / (count - 1)))
    # The two ends stay on the line.
    points[0] = (40.0, -100.0)
    points[-1] = (40.0, -95.0)
    return points


# ---- haversine and cumulative distance ----


@pytest.mark.parametrize("latitude", [0.0, 40.0, 64.0])
def test_one_degree_of_latitude_is_69_1_miles(latitude):
    miles = meters_to_miles(haversine_m((latitude, -100.0), (latitude + 1, -100.0)))

    assert miles == pytest.approx(69.1, rel=0.002)


def test_a_degree_of_longitude_shrinks_with_latitude():
    at_equator = haversine_m((0.0, 0.0), (0.0, 1.0))
    at_sixty = haversine_m((60.0, 0.0), (60.0, 1.0))

    assert at_sixty == pytest.approx(at_equator / 2, rel=1e-3)


def test_haversine_is_zero_for_one_point_and_the_same_both_ways():
    chicago, denver = (41.8756, -87.6244), (39.7392, -104.9849)

    assert haversine_m(chicago, chicago) == 0.0
    assert haversine_m(chicago, denver) == pytest.approx(haversine_m(denver, chicago))
    # About 918 miles as the crow flies.
    assert meters_to_miles(haversine_m(chicago, denver)) == pytest.approx(918, abs=5)


def test_cumulative_distances_add_up_leg_by_leg():
    points = [(0.0, 0.0), (0.0, 1.0), (0.0, 3.0)]
    one_degree = haversine_m((0.0, 0.0), (0.0, 1.0))

    cumulative = cumulative_distances(points)

    assert cumulative[0] == 0.0
    assert cumulative == pytest.approx([0.0, one_degree, 3 * one_degree])


def test_cumulative_distance_of_a_single_point_is_zero():
    assert cumulative_distances([(41.0, -87.0)]) == [0.0]


def test_cumulative_distance_of_no_points_is_zero():
    assert cumulative_distances([]) == [0.0]


def test_cumulative_distances_are_exactly_the_haversine_of_each_leg_added_up():
    rng = random.Random(7)
    points = [(41.0, -87.0)]
    for _ in range(2_000):
        lat, lon = points[-1]
        points.append((lat + rng.uniform(-0.01, 0.01), lon - rng.uniform(0.0, 0.02)))
    # A repeated point, as providers sometimes send.
    points.append(points[-1])

    expected = [0.0]
    for previous, point in zip(points, points[1:], strict=False):
        expected.append(expected[-1] + haversine_m(previous, point))

    # Not approximately: the quicker loop must not move a checkpoint by a hair.
    assert cumulative_distances(points) == expected


# ---- position at a distance ----


def test_position_halfway_along_a_two_point_line_is_the_midpoint():
    points = [(40.0, -100.0), (41.0, -98.0)]
    cumulative = cumulative_distances(points)

    assert position_at_distance(points, cumulative, cumulative[-1] / 2) == pytest.approx(
        (40.5, -99.0)
    )


def test_position_is_interpolated_inside_the_segment_that_holds_the_distance():
    points = [(0.0, 0.0), (0.0, 1.0), (0.0, 3.0)]
    cumulative = cumulative_distances(points)

    # Half of the total is a quarter of the way into the second, longer segment.
    lat, lon = position_at_distance(points, cumulative, cumulative[-1] / 2)

    assert (lat, lon) == pytest.approx((0.0, 1.5))


def test_position_at_a_vertex_is_that_vertex():
    points = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
    cumulative = cumulative_distances(points)

    assert position_at_distance(points, cumulative, cumulative[1]) == pytest.approx((0.0, 1.0))


def test_position_before_the_start_and_past_the_end_is_clamped():
    points = [(40.0, -100.0), (41.0, -98.0)]
    cumulative = cumulative_distances(points)

    assert position_at_distance(points, cumulative, -5.0) == points[0]
    assert position_at_distance(points, cumulative, 0.0) == points[0]
    assert position_at_distance(points, cumulative, cumulative[-1]) == points[-1]
    assert position_at_distance(points, cumulative, cumulative[-1] + 1_000) == points[-1]


def test_position_copes_with_repeated_points():
    points = [(0.0, 0.0), (0.0, 1.0), (0.0, 1.0), (0.0, 2.0)]
    cumulative = cumulative_distances(points)

    assert position_at_distance(points, cumulative, cumulative[-1] * 0.75) == pytest.approx(
        (0.0, 1.5)
    )


def test_position_on_an_empty_line_is_an_error():
    with pytest.raises(ValueError):
        position_at_distance([], [], 10.0)


# ---- Douglas-Peucker ----


def test_simplifying_a_noisy_line_keeps_both_ends_and_stays_within_the_tolerance():
    points = _noisy_line(10_000, noise_m=200)
    tolerance_m = 50.0

    kept = simplify_indices(points, tolerance_m)

    assert kept[0] == 0
    assert kept[-1] == len(points) - 1
    assert kept == sorted(set(kept))
    # The noise is larger than the tolerance, so some points stay and some go.
    assert 2 < len(kept) < len(points)
    assert _farthest_dropped_m(points, kept) <= tolerance_m + 1e-6


def test_noise_smaller_than_the_tolerance_leaves_only_the_two_ends():
    points = _noisy_line(2_000, noise_m=5)

    assert simplify_indices(points, 20.0) == [0, len(points) - 1]


def test_a_larger_tolerance_keeps_fewer_points():
    points = _noisy_line(5_000, noise_m=200)

    fine = simplify_indices(points, 20.0)
    coarse = simplify_indices(points, 150.0)

    assert len(coarse) < len(fine)


def test_simplifying_keeps_a_sharp_corner():
    # East along the equator, then north: the corner is far from the straight line.
    points = [(0.0, lon / 10) for lon in range(11)] + [(lat / 10, 1.0) for lat in range(1, 11)]

    assert simplify_indices(points, 20.0) == [0, 10, 20]


@pytest.mark.parametrize("count", [0, 1, 2])
def test_lines_of_up_to_two_points_are_kept_whole(count):
    points = [(40.0 + index, -100.0) for index in range(count)]

    assert simplify_indices(points, 20.0) == list(range(count))


def test_simplifying_repeated_points_does_not_fail():
    points = [(40.0, -100.0)] * 50

    assert simplify_indices(points, 20.0) == [0, 49]


def test_simplify_to_limit_doubles_the_tolerance_until_the_line_fits():
    points = _noisy_line(10_000, noise_m=200)
    assert len(simplify_indices(points, 20.0)) > 300

    kept = simplify_to_limit(points, 300, 20.0)

    assert len(kept) <= 300
    assert kept[0] == 0
    assert kept[-1] == len(points) - 1
    # Indices still refer to the full line, in order, so each kept point keeps its mile.
    assert kept == sorted(set(kept))
    assert all(0 <= index < len(points) for index in kept)


def test_simplify_to_limit_uses_the_start_tolerance_when_the_line_already_fits():
    points = _noisy_line(2_000, noise_m=200)
    at_start = simplify_indices(points, 20.0)

    assert simplify_to_limit(points, len(at_start), 20.0) == at_start
    assert simplify_to_limit(points, 3_000, 20.0) == at_start


# ---- Web Mercator ----


@pytest.mark.parametrize(
    ("lat", "lon"),
    [
        (0.0, 0.0),
        (41.8756, -87.6244),
        (39.7392, -104.9849),
        (64.2008, -149.4937),
        (-33.8688, 151.2093),
        (85.0, 179.9),
    ],
)
def test_mercator_round_trip_is_within_a_millionth_of_a_degree(lat, lon):
    back_lat, back_lon = mercator_inverse(*mercator_forward(lat, lon))

    assert back_lat == pytest.approx(lat, abs=1e-6)
    assert back_lon == pytest.approx(lon, abs=1e-6)


def test_mercator_known_values():
    assert mercator_forward(0.0, 0.0) == pytest.approx((0.0, 0.0), abs=1e-6)
    x, _ = mercator_forward(0.0, 180.0)
    assert x == pytest.approx(math.pi * 6_378_137.0)
    # A square world: the top edge is as far from the equator as the side edge.
    _, y = mercator_forward(85.05112878, 0.0)
    assert y == pytest.approx(math.pi * 6_378_137.0, rel=1e-6)


def test_mercator_stretches_north_south_distances_by_one_over_cos_latitude():
    _, y_low = mercator_forward(59.995, 0.0)
    _, y_high = mercator_forward(60.005, 0.0)
    _, y_equator_low = mercator_forward(-0.005, 0.0)
    _, y_equator_high = mercator_forward(0.005, 0.0)

    ratio = (y_high - y_low) / (y_equator_high - y_equator_low)

    assert ratio == pytest.approx(1 / math.cos(math.radians(60)), rel=1e-4)


def test_mercator_clamps_the_poles_to_a_finite_value():
    _, y = mercator_forward(90.0, 0.0)

    assert math.isfinite(y)
    assert y == pytest.approx(mercator_forward(85.05112878, 0.0)[1])


# ---- bounding box ----


def test_bbox_is_west_south_east_north():
    points = [(41.8756, -87.6244), (39.7392, -104.9849), (40.5, -95.0)]

    assert bbox(points) == (-104.9849, 39.7392, -87.6244, 41.8756)
