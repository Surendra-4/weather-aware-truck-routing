"""Fetch and score hourly weather for corridor grid points."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from planner.domain.constants import HEATMAP_HOURS
from planner.domain.risk import heatmap_severity
from planner.errors import PlannerError


def _default_weather(points, first_hour, last_hour):
    from planner.clients.open_meteo import fetch_hourly

    return fetch_hourly(points, first_hour, last_hour)


def heatmap(start: datetime, points, load_lb: int, *, fetch_hourly: Callable = _default_weather):
    """Return 49 hourly severity values for every corridor point."""
    start = start.astimezone(UTC)
    end = start + timedelta(hours=HEATMAP_HOURS)
    result = fetch_hourly(points, start, end)
    if isinstance(result, (list, tuple)):
        result = {
            tuple(round(v, 3) for v in point): value
            for point, value in zip(points, result, strict=True)
        }
    times = tuple(start + timedelta(hours=i) for i in range(HEATMAP_HOURS + 1))
    severity = []
    for point in points:
        series = result.get(tuple(round(v, 3) for v in point)) or result.get(point)
        if series is None:
            raise PlannerError("weather_unavailable")
        row = []
        for hour in times:
            try:
                sample = series.sample_at(hour)
                row.append(
                    heatmap_severity(
                        sample.wind_mph,
                        sample.gust_mph,
                        sample.rain_in_hr,
                        sample.snow_in_hr,
                        load_lb,
                    )
                )
            except (ValueError, PlannerError) as exc:
                raise PlannerError("weather_unavailable") from exc
        severity.append(row)
    return {"start": start, "hours": HEATMAP_HOURS, "times": times, "severity": severity}
