"""Recommendation rules for routes with No Travel miles (PLAN.md M2.6, tests 6 and 7)."""

from datetime import UTC, datetime

from planner.domain.models import RiskLevel, RoutePlan, RouteSummary
from planner.domain.recommend import recommend


def _route(
    route_id: str,
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    average: float = 0.0,
    duration: float = 3600.0,
    total: float = 1000.0,
) -> RoutePlan:
    miles = {
        "low": total - no_travel - severe - high,
        "moderate": 0.0,
        "high": high,
        "severe": severe,
        "no_travel": no_travel,
    }
    summary = RouteSummary(miles, average, RiskLevel.LOW, 0, 0, 0, 0)
    arrive = datetime(2026, 12, 8, tzinfo=UTC)
    return RoutePlan(route_id, total, duration, arrive, 0, (0, 0, 1, 1), (), (), summary)


def test_route_with_no_travel_miles_never_beats_one_without():
    # B is faster and has no Severe miles, but 30 miles of it cannot be driven.
    routes = [
        _route("A", severe=20, duration=5000),
        _route("B", no_travel=30, duration=500),
    ]

    ranked, recommendation = recommend(routes)

    assert recommendation.route_id == "A"
    assert recommendation.decided_by == "no_travel_miles"
    assert recommendation.status == "caution"
    assert recommendation.reasons == ("No Travel miles: A 0, B 30",)
    assert [(route.id, route.rank) for route in ranked] == [("A", 1), ("B", 2)]


def test_clean_route_wins_even_with_more_severe_miles_than_a_no_travel_route():
    # The shape of a real Chicago to Denver plan: A had slightly fewer Severe
    # miles than B, so it won by luck before the No Travel step was fixed.
    routes = [
        _route("A", severe=46),
        _route("B", no_travel=200, severe=45),
        _route("C", no_travel=250, severe=200),
    ]

    ranked, recommendation = recommend(routes)

    assert recommendation.route_id == "A"
    assert recommendation.decided_by == "no_travel_miles"
    assert recommendation.reasons == ("No Travel miles: A 0, B 200, C 250",)
    assert {route.id: route.rank for route in ranked} == {"A": 1, "B": 2, "C": 3}


def test_every_route_has_no_travel_miles_names_the_least_exposed():
    routes = [
        _route("A", no_travel=40),
        _route("B", no_travel=10),
        _route("C", no_travel=25),
    ]

    ranked, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.status == "no_travel"
    assert recommendation.decided_by == "no_travel_miles"
    assert recommendation.headline == (
        "Travel is not advised at this departure time. Route B is the least exposed."
    )
    assert {route.id: route.rank for route in ranked} == {"B": 1, "C": 2, "A": 3}
    assert [route.id for route in ranked] == ["A", "B", "C"]


def test_no_travel_line_is_left_out_when_no_route_has_any():
    routes = [_route("A", severe=25), _route("B")]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "severe_miles"
    assert recommendation.reasons == ("Severe miles: A 25, B 0",)
