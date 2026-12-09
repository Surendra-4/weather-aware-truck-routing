"""Miles by level, average risk and the coloured map segments (PLAN.md M2.5)."""

from datetime import UTC, datetime

import pytest

from planner.domain.geo import cumulative_distances
from planner.domain.models import Checkpoint, RiskAssessment, RiskLevel, WeatherSample
from planner.domain.scoring import build_segments, stretches, summarize_checkpoints
from planner.domain.units import miles_to_meters

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel
ETA = datetime(2026, 12, 8, 20, tzinfo=UTC)


def _checkpoints(miles, levels, weather=None):
    """Return one checkpoint per mile with the given levels (and weather, if any)."""
    weather = weather or [WeatherSample(0.0, 0.0, 0.0, 0.0)] * len(miles)
    return [
        Checkpoint(index, mile, 0.0, 0.0, ETA, sample, RiskAssessment(level, level, LOW, LOW))
        for index, (mile, level, sample) in enumerate(zip(miles, levels, weather, strict=True))
    ]


def _flat(coordinates):
    """Return a list of pairs as one flat list, which ``pytest.approx`` can compare."""
    return [value for pair in coordinates for value in pair]


def _equator_line(degrees: float, steps: int):
    """Return a line east along the equator with a point every ``degrees / steps``."""
    return [(0.0, degrees * step / steps) for step in range(steps + 1)]


def _segments(levels, miles, distance_mi, *, kept=None, steps=10):
    """Build segments on a straight line that the routing service says is ``distance_mi`` long.

    The line spans ``distance_mi / 100`` degrees of longitude, so mile ``m`` is
    at longitude ``m / 100`` whatever the line's measured length is.
    """
    points = _equator_line(distance_mi / 100, steps)
    kept = list(range(len(points))) if kept is None else kept
    return build_segments(
        points,
        cumulative_distances(points),
        miles_to_meters(distance_mi),
        kept,
        _checkpoints(miles, levels),
        distance_mi,
    )


# ---- stretches ----


def test_each_checkpoint_owns_the_road_halfway_to_its_neighbours():
    checkpoints = _checkpoints([0, 25, 50], [LOW, HIGH, LOW])

    assert stretches(checkpoints, 50) == [(0.0, 12.5), (12.5, 37.5), (37.5, 50)]


def test_the_last_stretches_follow_a_short_final_gap():
    checkpoints = _checkpoints([0, 25, 50, 60], [LOW] * 4)

    assert stretches(checkpoints, 60) == [(0.0, 12.5), (12.5, 37.5), (37.5, 55.0), (55.0, 60)]


def test_a_two_checkpoint_route_is_split_in_the_middle():
    checkpoints = _checkpoints([0, 8], [LOW, HIGH])

    assert stretches(checkpoints, 8) == [(0.0, 4.0), (4.0, 8)]


# ---- summary ----


def test_low_high_low_gives_25_high_miles_and_25_low_miles():
    summary = summarize_checkpoints(_checkpoints([0, 25, 50], [LOW, HIGH, LOW]), 50)

    assert summary.miles_by_level == {
        "low": 25.0,
        "moderate": 0.0,
        "high": 25.0,
        "severe": 0.0,
        "no_travel": 0.0,
    }
    # 2 (High) x 25 miles / 50 miles.
    assert summary.average_risk == 1.0
    assert summary.worst_level is HIGH


@pytest.mark.parametrize(
    ("miles", "levels", "distance_mi"),
    [
        ([0, 25, 50], [LOW, HIGH, LOW], 50),
        ([0, 25, 50, 75, 100, 110], [LOW, MODERATE, SEVERE, SEVERE, NO_TRAVEL, HIGH], 110),
        ([0, 10, 20, 30, 33.3], [HIGH, LOW, LOW, MODERATE, LOW], 33.3),
        ([0, 8], [SEVERE, LOW], 8),
    ],
)
def test_miles_by_level_add_up_to_the_route_length(miles, levels, distance_mi):
    summary = summarize_checkpoints(_checkpoints(miles, levels), distance_mi)

    assert set(summary.miles_by_level) == {"low", "moderate", "high", "severe", "no_travel"}
    assert sum(summary.miles_by_level.values()) == pytest.approx(distance_mi)


def test_average_risk_weights_each_level_score_by_its_miles():
    # Stretches: 12.5 mi Low, 25 Moderate, 25 Severe, 25 Severe, 17.5 No Travel, 5 High.
    checkpoints = _checkpoints(
        [0, 25, 50, 75, 100, 110], [LOW, MODERATE, SEVERE, SEVERE, NO_TRAVEL, HIGH]
    )

    summary = summarize_checkpoints(checkpoints, 110)

    assert summary.miles_by_level == pytest.approx(
        {"low": 12.5, "moderate": 25.0, "high": 5.0, "severe": 50.0, "no_travel": 17.5}
    )
    assert summary.average_risk == pytest.approx((25 * 1 + 50 * 3 + 17.5 * 4 + 5 * 2) / 110)
    assert summary.worst_level is NO_TRAVEL


def test_average_risk_runs_from_0_to_4():
    miles = [0, 25, 50]

    assert summarize_checkpoints(_checkpoints(miles, [LOW] * 3), 50).average_risk == 0.0
    assert summarize_checkpoints(_checkpoints(miles, [NO_TRAVEL] * 3), 50).average_risk == 4.0


def test_summary_reports_the_largest_weather_values():
    weather = [
        WeatherSample(wind_mph=12.0, gust_mph=38.2, rain_in_hr=0.0, snow_in_hr=0.0),
        WeatherSample(wind_mph=22.4, gust_mph=30.0, rain_in_hr=0.12, snow_in_hr=0.0),
        WeatherSample(wind_mph=5.0, gust_mph=9.0, rain_in_hr=0.02, snow_in_hr=1.4),
    ]
    checkpoints = _checkpoints([0, 25, 50], [HIGH, MODERATE, HIGH], weather)

    summary = summarize_checkpoints(checkpoints, 50)

    assert summary.max_wind_mph == 22.4
    assert summary.max_gust_mph == 38.2
    assert summary.max_rain_in_hr == 0.12
    assert summary.max_snow_in_hr == 1.4
    assert summary.worst_level is HIGH


# ---- map segments ----


def test_low_high_low_becomes_three_segments_split_at_the_midpoints():
    segments = _segments([LOW, HIGH, LOW], [0, 25, 50], 50)

    assert [(s.level, s.from_mi, s.to_mi) for s in segments] == [
        (LOW, 0.0, 12.5),
        (HIGH, 12.5, 37.5),
        (LOW, 37.5, 50),
    ]


def test_segment_ends_are_the_positions_at_its_start_and_end_miles():
    segments = _segments([LOW, HIGH, LOW], [0, 25, 50], 50)

    # Coordinates are (longitude, latitude); mile m is at longitude m / 100.
    assert segments[0].coordinates[0] == (0.0, 0.0)
    assert segments[0].coordinates[-1] == pytest.approx((0.125, 0.0))
    assert segments[1].coordinates[0] == pytest.approx((0.125, 0.0))
    assert segments[1].coordinates[-1] == pytest.approx((0.375, 0.0))
    assert segments[2].coordinates[0] == pytest.approx((0.375, 0.0))
    assert segments[2].coordinates[-1] == pytest.approx((0.5, 0.0))


def test_neighbouring_segments_share_their_boundary_point():
    segments = _segments([LOW, HIGH, SEVERE, LOW, MODERATE], [0, 25, 50, 75, 100], 100, steps=37)

    assert len(segments) == 5
    for before, after in zip(segments, segments[1:], strict=False):
        assert before.to_mi == after.from_mi
        assert before.coordinates[-1] == after.coordinates[0]
    assert segments[0].from_mi == 0.0
    assert segments[-1].to_mi == 100


def test_segment_holds_the_simplified_points_strictly_inside_it():
    # Points every 0.05 degrees (5 miles); the High segment runs from mile 12.5 to 37.5.
    segments = _segments([LOW, HIGH, LOW], [0, 25, 50], 50)

    inside = segments[1].coordinates[1:-1]

    assert _flat(inside) == pytest.approx(
        _flat([(0.15, 0.0), (0.2, 0.0), (0.25, 0.0), (0.3, 0.0), (0.35, 0.0)])
    )


def test_segments_draw_only_the_kept_points_of_the_simplified_line():
    # Only points 0, 5 and 10 (miles 0, 25 and 50) survive simplification.
    segments = _segments([LOW, HIGH, LOW], [0, 25, 50], 50, kept=[0, 5, 10])

    assert [len(segment.coordinates) for segment in segments] == [2, 3, 2]
    assert _flat(segments[1].coordinates) == pytest.approx(
        _flat([(0.125, 0.0), (0.25, 0.0), (0.375, 0.0)])
    )


def test_neighbouring_checkpoints_with_the_same_level_merge_into_one_segment():
    segments = _segments([LOW, LOW, HIGH, HIGH, LOW], [0, 25, 50, 75, 100], 100)

    assert [(s.level, s.from_mi, s.to_mi) for s in segments] == [
        (LOW, 0.0, 37.5),
        (HIGH, 37.5, 87.5),
        (LOW, 87.5, 100),
    ]


def test_a_route_with_one_level_is_one_segment_over_the_whole_line():
    segments = _segments([MODERATE] * 5, [0, 25, 50, 75, 100], 100)

    assert len(segments) == 1
    assert (segments[0].level, segments[0].from_mi, segments[0].to_mi) == (MODERATE, 0.0, 100)
    whole_line = [(lon, lat) for lat, lon in _equator_line(1.0, 10)]
    assert _flat(segments[0].coordinates) == pytest.approx(_flat(whole_line))


def test_segment_miles_match_the_summary():
    miles = [0, 25, 50, 75, 100, 110]
    levels = [LOW, MODERATE, SEVERE, SEVERE, NO_TRAVEL, HIGH]

    segments = _segments(levels, miles, 110)
    summary = summarize_checkpoints(_checkpoints(miles, levels), 110)

    by_level = dict.fromkeys(summary.miles_by_level, 0.0)
    for segment in segments:
        by_level[segment.level.value] += segment.to_mi - segment.from_mi
    assert by_level == pytest.approx(summary.miles_by_level)
