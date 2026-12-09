"""Which route is recommended, and the reasons shown for it (PLAN.md M2.6)."""

from datetime import UTC, datetime

import pytest

from planner.domain.models import RiskLevel, RoutePlan, RouteSummary
from planner.domain.recommend import recommend

HOUR_S = 3_600
TIED_LINE = "All criteria are tied, so the routing service's first choice is used."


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


# ---- 1 to 5: the brief's order of preference ----


def test_fewer_severe_miles_beats_a_much_shorter_time():
    routes = [
        _route("A", severe=25, average=0.075, duration=2 * HOUR_S),
        _route("B", high=10, average=0.02, duration=12 * HOUR_S),
    ]

    ranked, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "severe_miles"
    assert recommendation.reasons == ("Severe miles: A 25, B 0",)
    # Routes come back in their original order, with their ranks filled in.
    assert [(route.id, route.rank, route.recommended) for route in ranked] == [
        ("A", 2, False),
        ("B", 1, True),
    ]


def test_equal_severe_miles_then_fewer_high_miles_wins():
    routes = [
        _route("A", severe=10, high=30, average=0.09, duration=2 * HOUR_S),
        _route("B", severe=10, high=5, average=0.30, duration=9 * HOUR_S),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "high_miles"
    assert recommendation.reasons == ("Severe miles: A 10, B 10", "High miles: A 30, B 5")


def test_equal_severe_and_high_miles_then_lower_average_risk_wins():
    routes = [
        _route("A", severe=10, high=5, average=0.30, duration=2 * HOUR_S),
        _route("B", severe=10, high=5, average=0.20, duration=9 * HOUR_S),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "average_risk"
    assert recommendation.reasons == (
        "Severe miles: A 10, B 10",
        "High miles: A 5, B 5",
        "Average risk (0–4): A 0.30, B 0.20",
    )


@pytest.mark.parametrize(
    ("lower", "higher"),
    [
        (0.20, 0.25),
        # Pairs exactly 0.05 apart whose raw float difference is not exactly 0.05.
        (0.118, 0.168),
        (0.007, 0.057),
        (1.1, 1.15),
        (3.95, 4.0),
        # Shown as 0.200 and 0.250 by the API, so they must be decided the same way.
        (0.2, 0.25049),
    ],
)
def test_average_risk_exactly_0_05_apart_is_a_tie_and_the_shorter_time_wins(lower, higher):
    routes = [
        _route("A", average=lower, duration=100 * 60),
        _route("B", average=higher, duration=75 * 60),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "duration"
    assert recommendation.reasons[-1] == "Travel time: A 1 h 40 min, B 1 h 15 min"


def test_average_risk_more_than_0_05_apart_is_not_a_tie():
    routes = [
        _route("A", average=0.200, duration=100 * 60),
        _route("B", average=0.251, duration=75 * 60),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "A"
    assert recommendation.decided_by == "average_risk"


def test_everything_equal_keeps_the_routing_service_order():
    routes = [_route("A"), _route("B"), _route("C")]

    ranked, recommendation = recommend(routes)

    assert recommendation.route_id == "A"
    assert recommendation.decided_by == "provider_order"
    assert recommendation.reasons == (
        "Severe miles: A 0, B 0, C 0",
        "High miles: A 0, B 0, C 0",
        "Average risk (0–4): A 0.00, B 0.00, C 0.00",
        "Travel time: A 1 h 00 min, B 1 h 00 min, C 1 h 00 min",
        TIED_LINE,
    )
    assert [route.rank for route in ranked] == [1, 2, 3]


def test_miles_are_compared_in_tenths_so_float_noise_cannot_decide():
    # 10.04 and 10.0 Severe miles are both 10.0 to a tenth: time decides.
    routes = [
        _route("A", severe=10.04, duration=5 * HOUR_S),
        _route("B", severe=10.0, duration=4 * HOUR_S),
        _route("C", severe=10.0 + 1e-9, duration=3 * HOUR_S),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "C"
    assert recommendation.decided_by == "duration"


# ---- 6 and 7: No Travel miles ----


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


# ---- 8: status and headline ----


def test_status_is_ok_when_the_winner_has_no_high_or_severe_miles():
    _, recommendation = recommend([_route("A", severe=25), _route("B", duration=9 * HOUR_S)])

    assert recommendation.route_id == "B"
    assert recommendation.status == "ok"
    assert recommendation.headline == "Route B is recommended"


@pytest.mark.parametrize(
    ("high", "severe", "miles_text"),
    [
        (25.0, 0.0, "25"),
        (0.0, 12.5, "12.5"),
        (12.5, 12.5, "25"),
        (1_000.0, 250.04, "1250"),
    ],
)
def test_status_is_caution_when_the_winner_has_high_or_severe_miles(high, severe, miles_text):
    routes = [
        _route("A", no_travel=5, total=2_000),
        _route("B", high=high, severe=severe, total=2_000),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.status == "caution"
    assert recommendation.headline == (
        f"Route B is recommended, with High or Severe conditions on {miles_text} miles"
    )


def test_less_than_a_twentieth_of_a_mile_of_high_is_not_a_caution():
    # 0.04 miles rounds to 0.0: the headline must not say "on 0 miles".
    _, recommendation = recommend([_route("A", high=0.04)])

    assert recommendation.status == "ok"
    assert recommendation.headline == "Route A is recommended"


def test_status_is_no_travel_even_when_only_one_route_exists():
    _, recommendation = recommend([_route("A", no_travel=12.5, severe=40)])

    assert recommendation.status == "no_travel"
    assert recommendation.headline == (
        "Travel is not advised at this departure time. Route A is the least exposed."
    )


# ---- 9: ranks ----


def test_ranks_run_from_1_to_n_and_only_rank_1_is_recommended():
    routes = [
        _route("A", severe=30),
        _route("B", severe=10),
        _route("C", severe=20),
    ]

    ranked, recommendation = recommend(routes)

    assert [route.id for route in ranked] == ["A", "B", "C"]
    assert [route.rank for route in ranked] == [3, 1, 2]
    assert [route.recommended for route in ranked] == [False, True, False]
    assert recommendation.route_id == "B"


def test_lower_ranks_are_found_by_repeating_the_rules_on_the_rest():
    # C wins on Severe miles. Of A and B, B has fewer High miles.
    routes = [
        _route("A", severe=10, high=50, duration=1 * HOUR_S),
        _route("B", severe=10, high=5, duration=9 * HOUR_S),
        _route("C", severe=0, high=90, duration=5 * HOUR_S),
    ]

    ranked, _ = recommend(routes)

    assert {route.id: route.rank for route in ranked} == {"C": 1, "B": 2, "A": 3}


def test_one_route_is_recommended_as_the_only_route():
    ranked, recommendation = recommend([_route("A", high=25)])

    assert recommendation.route_id == "A"
    assert recommendation.decided_by == "only_route"
    assert recommendation.reasons == ("Only one route was found.",)
    assert [(route.id, route.rank, route.recommended) for route in ranked] == [("A", 1, True)]


def test_two_routes_are_ranked_1_and_2():
    ranked, recommendation = recommend([_route("A", high=25), _route("B")])

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "high_miles"
    assert [(route.id, route.rank, route.recommended) for route in ranked] == [
        ("A", 2, False),
        ("B", 1, True),
    ]


def test_ranking_does_not_change_the_routes_passed_in():
    routes = [_route("A", severe=5), _route("B")]

    ranked, _ = recommend(routes)

    assert [(route.rank, route.recommended) for route in routes] == [(0, False), (0, False)]
    assert all(
        after.summary is before.summary for after, before in zip(ranked, routes, strict=True)
    )


def test_no_routes_is_an_error():
    with pytest.raises(ValueError):
        recommend([])


# ---- 10: reasons ----


def test_reasons_stop_at_the_deciding_criterion():
    routes = [
        _route("A", severe=10, high=30, average=0.1),
        _route("B", severe=10, high=5, average=0.4),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.decided_by == "high_miles"
    assert recommendation.reasons == ("Severe miles: A 10, B 10", "High miles: A 30, B 5")


def test_no_travel_line_leads_the_reasons_when_any_route_has_no_travel_miles():
    routes = [
        _route("A", no_travel=10, severe=5),
        _route("B", no_travel=10),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "severe_miles"
    assert recommendation.reasons == ("No Travel miles: A 10, B 10", "Severe miles: A 5, B 0")


def test_reasons_list_every_route_even_one_already_ruled_out():
    routes = [
        _route("A", no_travel=5),
        _route("B", severe=10),
        _route("C", duration=9 * HOUR_S),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "C"
    assert recommendation.decided_by == "severe_miles"
    assert recommendation.reasons == (
        "No Travel miles: A 5, B 0, C 0",
        "Severe miles: A 0, B 10, C 0",
    )


def test_miles_in_reasons_show_at_most_one_decimal_and_no_trailing_zero():
    routes = [
        _route("A", severe=12.5),
        _route("B", severe=25.0),
        _route("C", severe=0.0),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.reasons == ("Severe miles: A 12.5, B 25, C 0",)


def test_miles_in_reasons_are_rounded_to_a_tenth():
    routes = [_route("A", severe=44.74), _route("B", severe=45.86), _route("C", severe=199.96)]

    _, recommendation = recommend(routes)

    assert recommendation.reasons == ("Severe miles: A 44.7, B 45.9, C 200",)


def test_average_risk_in_reasons_shows_two_decimals():
    routes = [_route("A", average=0.148), _route("B", average=1.0), _route("C", average=0.3)]

    _, recommendation = recommend(routes)

    assert recommendation.decided_by == "average_risk"
    assert recommendation.reasons[-1] == "Average risk (0–4): A 0.15, B 1.00, C 0.30"


def test_travel_time_in_reasons_shows_hours_and_two_digit_minutes():
    routes = [
        _route("A", duration=43_500),
        _route("B", duration=59 * 60),
        _route("C", duration=30 * HOUR_S + 29),
    ]

    _, recommendation = recommend(routes)

    assert recommendation.route_id == "B"
    assert recommendation.decided_by == "duration"
    assert recommendation.reasons[-1] == "Travel time: A 12 h 05 min, B 0 h 59 min, C 30 h 00 min"
