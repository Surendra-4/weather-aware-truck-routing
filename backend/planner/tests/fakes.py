"""Deterministic provider fakes for the tests and the browser fixtures, and small test helpers."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from planner.domain.models import HourlySeries, Place, RawRoute, weather_key
from planner.domain.units import miles_to_meters

FIXTURES = Path(__file__).parent / "fixtures"
# A made-up TomTom key. Tests use it in place of the real one from ``.env``.
TOMTOM_KEY = "tt-test-key-0123456789abcdef"


def load_fixture(name: str):
    """Return a hand-made provider answer from ``fixtures/`` as parsed JSON."""
    return json.loads((FIXTURES / name).read_text())


def raising(error: Exception):
    """Return a stand-in for a service or provider that raises ``error`` when called."""

    def call(*args, **kwargs):
        raise error

    return call


def _hours(start: datetime, end: datetime) -> tuple[datetime, ...]:
    """Return every hour of a forecast window, from ``start`` to ``end`` inclusive."""
    count = int((end - start).total_seconds() // 3600) + 1
    return tuple(start + timedelta(hours=index) for index in range(count))


def fake_routes(origin: Place, destination: Place, depart_at: datetime, load_lb: int, *, now=None):
    """Return three deterministic routes from (0, 0) to (1, 1) that bow apart.

    Route B runs straight; A and C bow to either side, so the three lines can be
    told apart and clicked on a map. Lengths are fixed and do not depend on the
    request: A is 120 miles, B is 110 and C is 100, all driven at 50 mph.
    """
    del origin, destination, depart_at, load_lb, now
    routes = []
    shapes = ((120, (0.2, 0.6)), (110, (0.5, 0.5)), (100, (0.6, 0.2)))
    for index, (miles, middle) in enumerate(shapes):
        points = ((0.0, 0.0), middle, (1.0, 1.0))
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
    """Return hourly weather with a severe wind band that only route B crosses.

    Inside the band around (0.5, 0.5) the wind is a steady 40 mph. Everywhere
    else it is calm and cycles through 12, 14, 16 and 18 mph hour by hour, so
    the heatmap changes when the forecast slider moves. Gusts are 2 mph higher.
    """
    times = _hours(start, end)
    hours = len(times)
    result = {}
    for lat, lon in points:
        in_band = 0.4 < lat < 0.6 and 0.4 < lon < 0.6
        wind = tuple(40.0 if in_band else 12.0 + 2.0 * (index % 4) for index in range(hours))
        result[weather_key((lat, lon))] = HourlySeries(
            times=times,
            wind_mph=wind,
            gust_mph=tuple(value + 2 for value in wind),
            rain_in_hr=tuple(0.0 for _ in times),
            snow_in_hr=tuple(0.0 for _ in times),
        )
    return result


def steady_weather(wind=12.0, gust=None, rain=0.0, snow=0.0):
    """Return a weather source with the same values at every point and hour."""

    def fetch(points, start, end):
        times = _hours(start, end)
        series = HourlySeries(
            times=times,
            wind_mph=(wind,) * len(times),
            gust_mph=(gust,) * len(times),
            rain_in_hr=(rain,) * len(times),
            snow_in_hr=(snow,) * len(times),
        )
        return {weather_key(point): series for point in points}

    return fetch


def hourly_weather(points, start, end):
    """Return wind and gust that equal the hour index, so every hour can be told apart."""
    times = _hours(start, end)
    wind = tuple(float(hour) for hour in range(len(times)))
    dry = (0.0,) * len(times)
    series = HourlySeries(times, wind, wind, dry, dry)
    return {weather_key(point): series for point in points}
