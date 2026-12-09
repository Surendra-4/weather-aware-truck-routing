"""Which route to recommend, and why.

The assignment prefers, in order: fewest Severe miles, fewest High miles, lowest
average risk, shortest travel time. Two things are added around that list:

* No Travel miles are compared first. The assignment does not rank them, but a route
  that cannot be driven must never beat one that can.
* Average risk within ``AVG_RISK_TIE_TOLERANCE`` of the best counts as a tie,
  so that travel time decides between routes whose risk is practically equal.

Comparisons use whole numbers (tenths of a mile, thousandths of average risk)
so that floating-point noise can never change a result.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from .constants import AVG_RISK_TIE_TOLERANCE
from .models import Recommendation, RoutePlan

_TOLERANCE_THOUSANDTHS = round(AVG_RISK_TIE_TOLERANCE * 1000)


def _tenths(route: RoutePlan, level: str) -> int:
    """Miles at a level, in whole tenths of a mile."""
    return round(route.summary.miles_by_level[level] * 10)


def _risk_thousandths(route: RoutePlan) -> int:
    return round(route.summary.average_risk * 1000)


def _fmt_miles(tenths: int) -> str:
    """Format tenths of a mile with at most one decimal: 0, 25, 12.5."""
    whole, tenth = divmod(tenths, 10)
    return f"{whole}.{tenth}" if tenth else str(whole)


def _fmt_duration(seconds: float) -> str:
    """Format seconds as hours and minutes: 12 h 05 min."""
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min"


def _line(label: str, routes: Sequence[RoutePlan], value: Callable[[RoutePlan], str]) -> str:
    return f"{label}: " + ", ".join(f"{route.id} {value(route)}" for route in routes)


def pick_best(routes: Sequence[RoutePlan]) -> tuple[RoutePlan, str, tuple[str, ...]]:
    """Return the best route, the criterion that decided it, and the reasons to show.

    The reasons list one line per criterion that was looked at, with every
    route's value, and stop at the criterion that left a single route.
    """
    routes = tuple(routes)
    if len(routes) == 1:
        return routes[0], "only_route", ("Only one route was found.",)

    remaining = list(routes)
    reasons: list[str] = []
    mile_steps = (
        ("no_travel_miles", "No Travel miles", "no_travel"),
        ("severe_miles", "Severe miles", "severe"),
        ("high_miles", "High miles", "high"),
    )
    for key, label, level in mile_steps:
        fewest = min(_tenths(route, level) for route in remaining)
        # The No Travel line is shown only when some route has No Travel miles.
        if level == "no_travel" and all(_tenths(route, level) == 0 for route in routes):
            continue
        reasons.append(_line(label, routes, lambda r, lv=level: _fmt_miles(_tenths(r, lv))))
        remaining = [route for route in remaining if _tenths(route, level) == fewest]
        if len(remaining) == 1:
            return remaining[0], key, tuple(reasons)

    lowest = min(_risk_thousandths(route) for route in remaining)
    reasons.append(_line("Average risk (0–4)", routes, lambda r: f"{r.summary.average_risk:.2f}"))
    remaining = [
        route for route in remaining if _risk_thousandths(route) <= lowest + _TOLERANCE_THOUSANDTHS
    ]
    if len(remaining) == 1:
        return remaining[0], "average_risk", tuple(reasons)

    shortest = min(round(route.duration_s) for route in remaining)
    reasons.append(_line("Travel time", routes, lambda r: _fmt_duration(r.duration_s)))
    remaining = [route for route in remaining if round(route.duration_s) == shortest]
    if len(remaining) == 1:
        return remaining[0], "duration", tuple(reasons)

    reasons.append("All criteria are tied, so the routing service's first choice is used.")
    return remaining[0], "provider_order", tuple(reasons)


def recommend(routes: Sequence[RoutePlan]) -> tuple[tuple[RoutePlan, ...], Recommendation]:
    """Rank the routes and describe the recommendation.

    Returns the routes in their original order with ``rank`` and ``recommended``
    filled in. Rank 1 is the best route; removing it and choosing again from the
    rest gives rank 2, and so on.
    """
    remaining = list(routes)
    ranks: dict[str, int] = {}
    decided_by = "only_route"
    reasons: tuple[str, ...] = ()
    winner: RoutePlan | None = None
    while remaining:
        best, criterion, lines = pick_best(remaining)
        if winner is None:
            winner, decided_by, reasons = best, criterion, lines
        ranks[best.id] = len(ranks) + 1
        remaining.remove(best)
    if winner is None:
        raise ValueError("at least one route is needed")

    ranked = tuple(
        replace(route, rank=ranks[route.id], recommended=ranks[route.id] == 1) for route in routes
    )
    exposed = _tenths(winner, "high") + _tenths(winner, "severe")
    if _tenths(winner, "no_travel") > 0:
        status = "no_travel"
        headline = (
            f"Travel is not advised at this departure time. Route {winner.id} is the least exposed."
        )
    elif exposed > 0:
        status = "caution"
        headline = (
            f"Route {winner.id} is recommended, with High or Severe conditions on "
            f"{_fmt_miles(exposed)} miles"
        )
    else:
        status = "ok"
        headline = f"Route {winner.id} is recommended"
    return ranked, Recommendation(winner.id, status, decided_by, headline, reasons)
