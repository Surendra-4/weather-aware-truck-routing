"""Severity of every corridor cell for each hour of the forecast."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from planner.clients import open_meteo
from planner.domain.constants import HEATMAP_HOURS
from planner.domain.geo import Point
from planner.domain.models import FetchHourly, HeatmapSeverity, forecast_at
from planner.domain.risk import heatmap_severity


def heatmap(
    start: datetime,
    points: Sequence[Point],
    load_lb: int,
    *,
    fetch_hourly: FetchHourly = open_meteo.fetch_hourly,
) -> HeatmapSeverity:
    """Return 49 hourly severity values (hours 0 to 48 from ``start``) for every point."""
    times = tuple(start + timedelta(hours=hour) for hour in range(HEATMAP_HOURS + 1))
    weather = fetch_hourly(list(points), times[0], times[-1])
    rows = []
    for point in points:
        series = forecast_at(weather, point)
        rows.append(tuple(heatmap_severity(*series.raw_at(hour), load_lb) for hour in times))
    return HeatmapSeverity(start=start, hours=HEATMAP_HOURS, times=times, severity=tuple(rows))
