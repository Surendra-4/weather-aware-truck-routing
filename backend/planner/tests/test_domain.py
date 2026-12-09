from datetime import UTC, datetime

import pytest

from planner.domain.checkpoints import (
    checkpoint_miles,
    choose_interval,
    eta_offset_s,
    round_up_hour,
)
from planner.domain.models import (
    RiskLevel,
    RoutePlan,
    RouteSummary,
)
from planner.domain.recommend import recommend
from planner.domain.risk import classify_weather, heatmap_severity
from planner.domain.units import miles_to_meters
from planner.errors import RouteTooLongError


def test_risk_boundaries_and_load_rules():
    assert classify_weather(24.9, 0, 0, 0, 0).level is RiskLevel.LOW
    assert classify_weather(25, 0, 0, 0, 0).level is RiskLevel.MODERATE
    assert classify_weather(35, 0, 0, 0, 0).level is RiskLevel.HIGH
    assert classify_weather(45, 0, 0, 0, 30_000).level is RiskLevel.SEVERE
    assert classify_weather(45, 0, 0, 0, 30_001).load_rule == "L2"
    assert classify_weather(45, 0, 0, 0, 30_001).level is RiskLevel.NO_TRAVEL
    assert classify_weather(40, 0, 0, 0, 40_001).load_rule == "L3"
    assert classify_weather(55, 0, 0, 0, 0).level is RiskLevel.NO_TRAVEL
    assert classify_weather(10, 46, 0, 0, 0).level is RiskLevel.SEVERE
    assert classify_weather(10, 0, 0.25, 0, 0).level is RiskLevel.HIGH
    assert classify_weather(10, 0, 0, 3.01, 0).level is RiskLevel.NO_TRAVEL


def test_heatmap_severity_is_continuous_and_load_aware():
    assert heatmap_severity(25, 0, 0, 0, 0) == 0.25
    assert heatmap_severity(30, 0, 0, 0, 0) == 0.38
    assert heatmap_severity(40, 0, 0, 0, 40_001) == 0.88
    assert heatmap_severity(50, 0, 0, 0, 30_001) == 1.0
    assert heatmap_severity(0, 0, 1.001, 0, 0) == 1.0


def test_checkpoint_spacing_interval_and_eta():
    assert checkpoint_miles(100, 25) == [0, 25, 50, 75, 100]
    assert checkpoint_miles(60, 25) == [0, 25, 50, 60]
    assert checkpoint_miles(8, 10) == [0, 8]
    # Three routes of the same length share 360 intervals, 120 each.
    assert choose_interval([1_000] * 3, 10) == 10
    assert choose_interval([1_500] * 3, 10) == 25
    assert choose_interval([3_500] * 3, 25) == 50
    with pytest.raises(RouteTooLongError):
        choose_interval([6_500] * 3, 50)
    # The real Chicago to Denver options: 352 intervals at 10 miles, so 10 is kept.
    assert choose_interval([1_007.2, 1_166.8, 1_339.9], 10) == 10
    progress = ((0, 0), (miles_to_meters(60), 7200), (miles_to_meters(120), 10800))
    assert eta_offset_s(progress, 30) == 3600
    assert eta_offset_s(progress, 90) == 9000
    at = datetime(2026, 12, 8, 14, 0, 1, tzinfo=UTC)
    assert round_up_hour(at) == datetime(2026, 12, 8, 15, tzinfo=UTC)


def _route(route_id: str, severe: float, high: float, average: float, duration: float):
    miles = {
        "low": 100 - severe - high,
        "moderate": 0,
        "high": high,
        "severe": severe,
        "no_travel": 0,
    }
    summary = RouteSummary(
        miles,
        average,
        RiskLevel.SEVERE if severe else RiskLevel.HIGH if high else RiskLevel.LOW,
        0,
        0,
        0,
        0,
    )
    return RoutePlan(route_id, 100, duration, datetime.now(UTC), 0, (0, 0, 1, 1), (), (), summary)


def test_recommendation_prefers_severe_then_high_then_time():
    routes = [_route("A", 25, 0, 0.1, 1000), _route("B", 0, 10, 0.2, 500)]
    ranked, recommendation = recommend(routes)
    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "severe_miles"
    # Routes come back in their original order, with their ranks filled in.
    assert [(route.id, route.rank, route.recommended) for route in ranked] == [
        ("A", 2, False),
        ("B", 1, True),
    ]


def test_recommendation_time_breaks_average_risk_ties():
    routes = [_route("A", 0, 0, 0.20, 600), _route("B", 0, 0, 0.25, 300)]
    _, recommendation = recommend(routes)
    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "duration"
