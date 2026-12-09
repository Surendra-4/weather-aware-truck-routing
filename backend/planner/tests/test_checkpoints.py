"""Checkpoint miles, the sampling interval, positions and ETAs (PLAN.md M2.4)."""

from datetime import UTC, datetime

import pytest

from planner.domain.checkpoints import (
    checkpoint_miles,
    choose_interval,
    eta_offset_s,
    floor_hour,
    positions_at_miles,
    round_up_hour,
    validate_duration,
)
from planner.domain.geo import cumulative_distances
from planner.domain.units import miles_to_meters
from planner.errors import PlannerError, RouteTooLongError

HOUR_S = 3_600
# A 120-mile route: the first 60 miles take two hours, the last 60 take one.
PROGRESS = (
    (0.0, 0.0),
    (miles_to_meters(60), 2 * HOUR_S),
    (miles_to_meters(120), 3 * HOUR_S),
)


def _at(hour: int, minute: int = 0, second: int = 0, microsecond: int = 0) -> datetime:
    return datetime(2026, 12, 8, hour, minute, second, microsecond, tzinfo=UTC)


# ---- checkpoint miles ----


@pytest.mark.parametrize(
    ("distance_mi", "interval_mi", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),
        (60, 25, [0, 25, 50, 60]),
        (8, 10, [0, 8]),
        # A multiple within half a mile of the destination is dropped.
        (50.2, 25, [0, 25, 50.2]),
        (50.5, 25, [0, 25, 50.5]),
        (50.6, 25, [0, 25, 50, 50.6]),
        (100, 10, [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]),
        (100, 50, [0, 50, 100]),
        (10, 10, [0, 10]),
    ],
)
def test_checkpoint_miles(distance_mi, interval_mi, expected):
    assert checkpoint_miles(distance_mi, interval_mi) == expected


@pytest.mark.parametrize("interval_mi", [10, 25, 50])
@pytest.mark.parametrize("distance_mi", [0.4, 8, 99.7, 1_003.4, 2_790.1])
def test_a_route_always_starts_at_mile_0_and_ends_at_its_destination(distance_mi, interval_mi):
    miles = checkpoint_miles(distance_mi, interval_mi)

    assert miles[0] == 0
    assert miles[-1] == distance_mi
    assert miles == sorted(set(miles))
    # Every checkpoint between the two ends is a multiple of the interval.
    assert all(mile % interval_mi == 0 for mile in miles[1:-1])


# ---- interval choice ----
# The code differs from PLAN.md 6.4 on purpose: the limit is 360 intervals for
# all the routes of a plan together, not 120 for the longest route.


@pytest.mark.parametrize(
    ("route_miles", "requested", "expected"),
    [
        pytest.param([1_000] * 3, 10, 10, id="3 x 1,000 at 10 stays 10"),
        pytest.param([1_500] * 3, 10, 25, id="3 x 1,500 at 10 becomes 25"),
        pytest.param([3_500] * 3, 25, 50, id="3 x 3,500 at 25 becomes 50"),
        pytest.param([3_500] * 3, 10, 50, id="3 x 3,500 at 10 becomes 50"),
        pytest.param([1_007.2, 1_166.8, 1_339.9], 10, 10, id="Chicago to Denver at 10 stays 10"),
        pytest.param([1_200] * 3, 10, 10, id="exactly 360 intervals fits"),
        pytest.param([1_200, 1_200, 1_200.1], 10, 25, id="361 intervals does not fit"),
        pytest.param([3_600], 10, 10, id="one route may use the whole budget"),
        pytest.param([3_601], 10, 25, id="one route over the budget steps up"),
        pytest.param([1_500] * 3, 25, 25, id="a larger request is kept"),
        pytest.param([100, 110, 120], 50, 50, id="short routes at 50"),
        pytest.param([6_000] * 3, 10, 50, id="3 x 6,000 fits at 50"),
    ],
)
def test_choose_interval(route_miles, requested, expected):
    assert choose_interval(route_miles, requested) == expected


@pytest.mark.parametrize("requested", [10, 25, 50])
def test_routes_too_long_for_any_interval_raise_route_too_long(requested):
    with pytest.raises(RouteTooLongError) as raised:
        choose_interval([6_500] * 3, requested)

    assert isinstance(raised.value, PlannerError)
    assert raised.value.code == "route_too_long"


def test_the_interval_never_steps_down_from_the_request():
    assert choose_interval([10], 50) == 50


@pytest.mark.parametrize("requested", [0, 15, 100])
def test_an_interval_that_is_not_offered_is_rejected(requested):
    with pytest.raises(ValueError):
        choose_interval([100], requested)


# ---- position at a mile ----


def test_position_at_a_mile_uses_the_routing_service_miles_not_the_measured_ones():
    # One degree of longitude on the equator measures about 69 miles, but the
    # routing service says the road is 100 miles long.
    points = [(0.0, 0.0), (0.0, 1.0)]
    cumulative = cumulative_distances(points)

    positions = positions_at_miles(
        points, cumulative, miles_to_meters(100), [0.0, 25.0, 50.0, 100.0]
    )

    assert positions[0] == (0.0, 0.0)
    assert positions[1] == pytest.approx((0.0, 0.25))
    assert positions[2] == pytest.approx((0.0, 0.5))
    assert positions[3] == (0.0, 1.0)


def test_position_at_a_mile_follows_the_bends_of_the_line():
    # East for one degree, then north for one degree: the legs are equally long.
    points = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]
    cumulative = cumulative_distances(points)

    positions = positions_at_miles(points, cumulative, miles_to_meters(200), [50.0, 100.0, 150.0])

    assert positions[0] == pytest.approx((0.0, 0.5), abs=1e-3)
    assert positions[1] == pytest.approx((0.0, 1.0), abs=1e-3)
    assert positions[2] == pytest.approx((0.5, 1.0), abs=1e-3)


# ---- ETA ----


@pytest.mark.parametrize(
    ("mile", "hours"),
    [(0, 0), (30, 1), (60, 2), (90, 2.5), (120, 3)],
)
def test_eta_is_interpolated_between_progress_knots(mile, hours):
    assert eta_offset_s(PROGRESS, mile) == pytest.approx(hours * HOUR_S)


def test_eta_before_the_first_knot_and_past_the_last_is_clamped():
    assert eta_offset_s(PROGRESS, -1) == 0
    assert eta_offset_s(PROGRESS, 500) == 3 * HOUR_S


def test_eta_with_two_knots_is_constant_speed():
    progress = ((0.0, 0.0), (miles_to_meters(100), 2 * HOUR_S))

    assert eta_offset_s(progress, 25) == pytest.approx(HOUR_S / 2)
    assert eta_offset_s(progress, 100) == pytest.approx(2 * HOUR_S)


def test_eta_without_progress_is_zero():
    assert eta_offset_s((), 40) == 0.0


# ---- trip length ----


def test_a_route_of_exactly_96_hours_is_allowed():
    validate_duration(96 * HOUR_S)


def test_a_route_over_96_hours_raises_route_too_long():
    with pytest.raises(RouteTooLongError) as raised:
        validate_duration(96 * HOUR_S + 1)

    assert raised.value.code == "route_too_long"


# ---- forecast hour ----


@pytest.mark.parametrize(
    ("eta", "expected"),
    [
        pytest.param(_at(14), _at(14), id="14:00:00 stays 14:00"),
        pytest.param(_at(14, 0, 1), _at(15), id="14:00:01 becomes 15:00"),
        pytest.param(_at(14, 59), _at(15), id="14:59 becomes 15:00"),
        pytest.param(_at(14, 0, 0, 1), _at(15), id="one microsecond past becomes 15:00"),
        pytest.param(_at(14, 30), _at(15), id="14:30 becomes 15:00"),
        pytest.param(
            _at(23, 30), datetime(2026, 12, 9, 0, tzinfo=UTC), id="23:30 rolls over to the next day"
        ),
    ],
)
def test_eta_is_rounded_up_to_the_next_full_hour(eta, expected):
    assert round_up_hour(eta) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (_at(14), _at(14)),
        (_at(14, 0, 1), _at(14)),
        (_at(14, 59, 59, 999_999), _at(14)),
    ],
)
def test_floor_hour_drops_minutes_and_seconds(value, expected):
    assert floor_hour(value) == expected
