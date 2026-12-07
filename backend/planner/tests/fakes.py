"""Deterministic provider fakes used by local and browser fixtures."""

from __future__ import annotations

from datetime import datetime, timedelta

from planner.domain.models import HourlySeries, Place, RawRoute
from planner.domain.units import miles_to_meters


def fake_routes(origin: Place, destination: Place, depart_at: datetime, load_lb: int, *, now=None):
    """Return three deterministic straight routes with different lengths."""
    del origin, destination, depart_at, load_lb, now
    routes = []
    for index, miles in enumerate((100, 110, 120)):
        end_lat = 1.0 + index * 0.1
        points = ((0.0, 0.0), (end_lat, 1.0 + index * 0.1))
        length_m = miles_to_meters(miles)
        duration_s = (miles / 50) * 3600
        routes.append(
            RawRoute(
                points=points,
                length_m=length_m,
                duration_s=duration_s,
                traffic_delay_s=index * 60,
                progress=((0.0, 0.0), (length_m, duration_s)),
            )
        )
    return routes


def fake_weather(points, start: datetime, end: datetime):
    """Return hourly weather with a severe wind band on the second route."""
    hours = int((end - start).total_seconds() // 3600) + 1
    times = tuple(start + timedelta(hours=index) for index in range(hours))
    result = {}
    for lat, lon in points:
        wind = 46.0 if 1.04 < lat < 1.15 and 1.04 < lon < 1.15 else 12.0
        result[(round(lat, 3), round(lon, 3))] = HourlySeries(
            times=times,
            wind_mph=tuple(wind for _ in times),
            gust_mph=tuple(wind + 2 for _ in times),
            rain_in_hr=tuple(0.0 for _ in times),
            snow_in_hr=tuple(0.0 for _ in times),
        )
    return result
