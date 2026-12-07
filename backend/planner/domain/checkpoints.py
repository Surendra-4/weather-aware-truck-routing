"""Checkpoint spacing and ETA interpolation."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from ..errors import RouteTooLongError
from .constants import ALLOWED_INTERVALS_MI, MAX_INTERVALS_PER_ROUTE, MAX_TRIP_HOURS
from .geo import cumulative_distances, position_at_distance
from .models import RawRoute


def choose_interval(longest_miles: float, requested: int) -> int:
    """Choose a permitted interval that keeps each route within 120 samples."""
    if requested not in ALLOWED_INTERVALS_MI:
        raise ValueError("invalid interval")
    for interval in ALLOWED_INTERVALS_MI[ALLOWED_INTERVALS_MI.index(requested) :]:
        if math.ceil(longest_miles / interval) <= MAX_INTERVALS_PER_ROUTE:
            return interval
    raise RouteTooLongError()


def checkpoint_miles(distance_miles: float, interval_miles: int) -> list[float]:
    """Return origin, regular interval and destination checkpoint miles."""
    values = [
        float(i * interval_miles)
        for i in range(0, math.ceil(distance_miles / interval_miles))
        if i * interval_miles < distance_miles - 0.5
    ]
    if not values or values[0] != 0:
        values.insert(0, 0.0)
    if values[-1] != distance_miles:
        values.append(float(distance_miles))
    return values


def eta_offset_s(progress: tuple[tuple[float, float], ...], mile: float) -> float:
    """Interpolate travel seconds at a route mile."""
    distance_m = mile * 1609.344
    if not progress:
        return 0
    if distance_m <= progress[0][0]:
        return progress[0][1]
    for (d1, t1), (d2, t2) in zip(progress, progress[1:], strict=False):
        if distance_m <= d2:
            fraction = 0 if d2 == d1 else (distance_m - d1) / (d2 - d1)
            return t1 + fraction * (t2 - t1)
    return progress[-1][1]


def validate_duration(duration_s: float) -> None:
    """Reject routes longer than the supported 96-hour trip window."""
    if duration_s > MAX_TRIP_HOURS * 3600:
        raise RouteTooLongError()


def positions_for_route(route: RawRoute, miles: list[float]) -> list[tuple[float, float]]:
    """Interpolate route geometry positions at requested miles."""
    cumulative = cumulative_distances(route.points)
    scale = route.length_m / cumulative[-1] if cumulative[-1] else 1
    return [
        position_at_distance(route.points, cumulative, mile * 1609.344 / scale) for mile in miles
    ]


def round_up_hour(value: datetime) -> datetime:
    """Round an ETA up to its containing full UTC hour."""
    rounded = value.replace(minute=0, second=0, microsecond=0)
    if value != rounded:
        rounded += timedelta(hours=1)
    return rounded


choose_sampling_interval = choose_interval
get_checkpoint_miles = checkpoint_miles
interpolate_eta_seconds = eta_offset_s
