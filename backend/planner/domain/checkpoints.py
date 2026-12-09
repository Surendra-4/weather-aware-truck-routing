"""Where weather is sampled along a route, and when the truck gets there."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timedelta

from ..errors import PlannerError
from .constants import (
    ALLOWED_INTERVALS_MI,
    MAX_INTERVALS_PER_PLAN,
    MAX_TRIP_HOURS,
    METERS_PER_MILE,
)
from .geo import Point, position_at_distance


def choose_interval(route_miles: Sequence[float], requested: int) -> int:
    """Return the sampling interval every route in a plan will use.

    The driver's interval is kept when all the routes together need no more than
    ``MAX_INTERVALS_PER_PLAN`` intervals. Otherwise the next allowed interval
    that fits is used. If even the largest does not fit, the trip is too long.
    """
    if requested not in ALLOWED_INTERVALS_MI:
        raise ValueError(f"interval must be one of {ALLOWED_INTERVALS_MI}")
    for interval in ALLOWED_INTERVALS_MI[ALLOWED_INTERVALS_MI.index(requested) :]:
        needed = sum(math.ceil(miles / interval) for miles in route_miles)
        if needed <= MAX_INTERVALS_PER_PLAN:
            return interval
    raise PlannerError("route_too_long")


def checkpoint_miles(distance_miles: float, interval_miles: int) -> list[float]:
    """Return the miles at which a route is sampled.

    Every multiple of the interval from 0, then the destination. A multiple
    within half a mile of the destination is dropped, so two checkpoints never
    sit on top of each other. A route always has an origin and a destination.
    """
    miles = [0.0]
    step = 1
    while step * interval_miles < distance_miles - 0.5:
        miles.append(float(step * interval_miles))
        step += 1
    if distance_miles > 0:
        miles.append(float(distance_miles))
    return miles


def line_scale(cumulative: Sequence[float], length_m: float) -> float:
    """Return the metres the line itself measures for each metre the routing service reports.

    ``cumulative`` is the line's own measured distance at each point and
    ``length_m`` the length the service reports. Mile markers are counted in the
    service's miles, so a distance along the route is multiplied by this scale
    before it is looked up on the line.
    """
    measured = cumulative[-1]
    return measured / length_m if length_m and measured else 1.0


def positions_at_miles(
    points: Sequence[Point],
    cumulative: Sequence[float],
    length_m: float,
    miles: Sequence[float],
) -> list[Point]:
    """Return the position on a route at each mile, counted in the routing service's miles."""
    scale = line_scale(cumulative, length_m)
    return [
        position_at_distance(points, cumulative, mile * METERS_PER_MILE * scale) for mile in miles
    ]


def eta_offset_s(progress: Sequence[tuple[float, float]], mile: float) -> float:
    """Return the travel time in seconds to reach a mile.

    ``progress`` is a list of (distance in metres, seconds) knots from the
    routing service, starting at (0, 0) and ending at (length, duration). The
    time between two knots is interpolated in a straight line.
    """
    distance_m = mile * METERS_PER_MILE
    if distance_m <= progress[0][0]:
        return progress[0][1]
    for (d1, t1), (d2, t2) in zip(progress, progress[1:], strict=False):
        if distance_m <= d2:
            share = 0.0 if d2 == d1 else (distance_m - d1) / (d2 - d1)
            return t1 + share * (t2 - t1)
    return progress[-1][1]


def validate_duration(duration_s: float) -> None:
    """Reject a route that takes longer than the supported trip window."""
    if duration_s > MAX_TRIP_HOURS * 3600:
        raise PlannerError("route_too_long")


def round_up_hour(value: datetime) -> datetime:
    """Round a time up to the next full hour (unchanged if already on the hour).

    Hourly rain, snow and gust values cover the hour that ends at their
    timestamp, so the hour that contains an ETA is the one stamped at its end.
    """
    floored = floor_hour(value)
    return floored if floored == value else floored + timedelta(hours=1)


def floor_hour(value: datetime) -> datetime:
    """Round a time down to the start of its hour."""
    return value.replace(minute=0, second=0, microsecond=0)
