"""Route recommendation ranking."""

from __future__ import annotations

from .constants import AVG_RISK_TIE_TOLERANCE
from .models import Recommendation, RoutePlan


def _fmt_miles(value: float) -> str:
    """Format miles with at most one decimal."""
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _fmt_duration(seconds: float) -> str:
    """Format seconds as hours and minutes."""
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} min"


def pick_best(
    routes: list[RoutePlan] | tuple[RoutePlan, ...],
) -> tuple[RoutePlan, str, tuple[str, ...]]:
    """Choose one route using the brief's ordered criteria."""
    routes = tuple(routes)
    if len(routes) == 1:
        return routes[0], "only_route", ("Only one route was found.",)
    current = list(routes)
    display_routes = tuple(routes)
    reasons = []
    criteria = (
        (
            "no_travel_miles",
            "No Travel miles",
            lambda r: round(r.summary.miles_by_level["no_travel"] * 10),
        ),
        ("severe_miles", "Severe miles", lambda r: round(r.summary.miles_by_level["severe"] * 10)),
        ("high_miles", "High miles", lambda r: round(r.summary.miles_by_level["high"] * 10)),
    )
    for key, label, getter in criteria:
        values = [getter(r) for r in current]
        best = min(values)
        # Leave the No Travel line out only when no route has any. A route with
        # No Travel miles must never stay in the running beside one without.
        if key == "no_travel_miles" and max(values) == 0:
            continue
        reasons.append(
            f"{label}: " + ", ".join(f"{r.id} {_fmt_miles(getter(r) / 10)}" for r in display_routes)
        )
        current = [r for r in current if getter(r) == best]
        if len(current) == 1:
            return current[0], key, tuple(reasons)
    best_avg = min(r.summary.average_risk for r in current)
    current = [r for r in current if r.summary.average_risk <= best_avg + AVG_RISK_TIE_TOLERANCE]
    reasons.append(
        "Average risk (0–4): "
        + ", ".join(f"{r.id} {r.summary.average_risk:.2f}" for r in display_routes)
    )
    if len(current) == 1:
        return current[0], "average_risk", tuple(reasons)
    best_duration = min(r.duration_s for r in current)
    durations = [r for r in current if r.duration_s == best_duration]
    reasons.append(
        "Travel time: " + ", ".join(f"{r.id} {_fmt_duration(r.duration_s)}" for r in display_routes)
    )
    if len(durations) == 1:
        return durations[0], "duration", tuple(reasons)
    reasons.append("All criteria are tied, so the routing service's first choice is used.")
    return min(durations, key=lambda route: route.id), "provider_order", tuple(reasons)


def recommend(
    routes: list[RoutePlan] | tuple[RoutePlan, ...],
) -> tuple[tuple[RoutePlan, ...], Recommendation]:
    """Assign ranks and produce the recommendation banner."""
    remaining = list(routes)
    ranked = []
    deciding = "only_route"
    reasons: tuple[str, ...] = ()
    first_deciding = deciding
    first_reasons = reasons
    while remaining:
        winner, deciding, reasons = pick_best(remaining)
        if not ranked:
            first_deciding = deciding
            first_reasons = reasons
        ranked.append(winner)
        remaining.remove(winner)
    for rank, route in enumerate(ranked, 1):
        ranked[rank - 1] = route.__class__(
            **{**route.__dict__, "rank": rank, "recommended": rank == 1}
        )
    winner = ranked[0]
    summary = winner.summary
    high_severe = summary.miles_by_level["high"] + summary.miles_by_level["severe"]
    if summary.miles_by_level["no_travel"] > 0:
        status = "no_travel"
        headline = (
            f"Travel is not advised at this departure time. Route {winner.id} is the least exposed."
        )
    elif high_severe > 0:
        status = "caution"
        headline = (
            f"Route {winner.id} is recommended, with High or Severe conditions on "
            f"{_fmt_miles(high_severe)} miles"
        )
    else:
        status = "ok"
        headline = f"Route {winner.id} is recommended"
    return tuple(ranked), Recommendation(winner.id, status, first_deciding, headline, first_reasons)


rank_routes = recommend
