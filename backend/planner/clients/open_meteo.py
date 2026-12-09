"""Open-Meteo hourly forecast client with relay and point caching."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterable
from datetime import UTC, datetime

import requests
from django.core.cache import cache

from planner.domain.constants import (
    WEATHER_CACHE_TTL_S,
    WEATHER_CHUNK,
    WEATHER_GET_CHUNK,
    WEATHER_RETRY_AFTER_DEFAULT_S,
    WEATHER_RETRY_AFTER_MAX_WAIT_S,
)
from planner.domain.models import HourlySeries, weather_key
from planner.errors import PlannerError

logger = logging.getLogger(__name__)

DIRECT_BASE = "https://api.open-meteo.com"
FORECAST_PATH = "/v1/forecast"
TIMEOUT_S = 20
RELAY_FAILURE_STATUSES = {403, 500, 502, 503, 504}


def _hour_text(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:00")


def _point_key(point: tuple[float, float], start: datetime, end: datetime) -> str:
    return f"om:{point[0]:.3f}:{point[1]:.3f}:{_hour_text(start)}:{_hour_text(end)}"


def _params(points: list[tuple[float, float]], start: datetime, end: datetime) -> dict[str, str]:
    return {
        "latitude": ",".join(f"{lat:.3f}" for lat, _ in points),
        "longitude": ",".join(f"{lon:.3f}" for _, lon in points),
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": _hour_text(start),
        "end_hour": _hour_text(end),
    }


def _series(data: dict) -> HourlySeries:
    hourly = data.get("hourly", {})
    times = tuple(datetime.fromtimestamp(int(value), tz=UTC) for value in hourly.get("time", []))
    return HourlySeries(
        times=times,
        wind_mph=tuple(hourly.get("wind_speed_10m", [])),
        gust_mph=tuple(hourly.get("wind_gusts_10m", [])),
        rain_in_hr=tuple(hourly.get("rain", [])),
        snow_in_hr=tuple(hourly.get("snowfall", [])),
        showers_in_hr=tuple(hourly.get("showers", [])),
    )


def _request(
    method: str,
    url: str,
    *,
    params: dict[str, str],
    headers: dict[str, str],
) -> requests.Response:
    if method == "GET":
        return requests.get(url, params=params, headers=headers, timeout=TIMEOUT_S)
    return requests.post(url, data=params, headers=headers, timeout=TIMEOUT_S)


def _retry_after_s(response: requests.Response) -> int:
    """Return the seconds Open-Meteo asks the caller to wait."""
    try:
        return int(float(response.headers.get("Retry-After", "")))
    except (TypeError, ValueError):
        return WEATHER_RETRY_AFTER_DEFAULT_S


def _decode(response: requests.Response) -> list[HourlySeries]:
    try:
        body = response.json()
    except ValueError as exc:
        raise PlannerError("weather_unavailable") from exc
    if isinstance(body, dict) and body.get("error"):
        raise PlannerError("weather_unavailable")
    if isinstance(body, dict):
        body = [body]
    return [_series(item) for item in body]


def _ask_directly(params: dict[str, str], failure: str) -> requests.Response:
    """Send a request the relay failed on to Open-Meteo itself, without the relay key."""
    logger.warning("The weather relay failed (%s). Asking Open-Meteo directly.", failure)
    try:
        return _request("POST", DIRECT_BASE + FORECAST_PATH, params=params, headers={})
    except requests.RequestException as exc:
        raise PlannerError("weather_unavailable") from exc


def _fetch_chunk(
    base: str,
    points: list[tuple[float, float]],
    start: datetime,
    end: datetime,
    *,
    relay_key: str | None,
) -> list[HourlySeries]:
    params = _params(points, start, end)
    relay = base.rstrip("/") != DIRECT_BASE
    headers = {"X-Relay-Key": relay_key} if relay and relay_key else {}
    url = base.rstrip("/") + FORECAST_PATH
    # How the relay failed, if it did: the name of an exception or an HTTP status.
    relay_failure = None
    try:
        response = _request("POST", url, params=params, headers=headers)
    except requests.Timeout as exc:
        raise PlannerError("upstream_timeout") from exc
    except requests.RequestException as exc:
        if not relay:
            raise PlannerError("weather_unavailable") from exc
        relay_failure = type(exc).__name__
    else:
        if response.status_code == 429:
            retry = _retry_after_s(response)
            if retry > WEATHER_RETRY_AFTER_MAX_WAIT_S:
                raise PlannerError("weather_rate_limited", retry_after_s=retry)
            # A short wait is cheaper for the driver than an error: wait and ask once more.
            logger.warning(
                "The weather request was rate limited (HTTP %s). Waiting %s s to ask once more.",
                response.status_code,
                retry,
            )
            time.sleep(retry)
            try:
                response = _request("POST", url, params=params, headers=headers)
            except requests.RequestException as exc:
                raise PlannerError("weather_rate_limited", retry_after_s=retry) from exc
            if response.status_code == 429:
                raise PlannerError("weather_rate_limited", retry_after_s=_retry_after_s(response))
        if relay and response.status_code in RELAY_FAILURE_STATUSES:
            relay_failure = f"HTTP {response.status_code}"

    # The one place that gives up on the relay. The direct request is sent once.
    # A rate limit it answers with is reported, not waited on: the page shows
    # the wait and asks again by itself.
    if relay_failure:
        response = _ask_directly(params, relay_failure)
        if response.status_code == 429:
            raise PlannerError("weather_rate_limited", retry_after_s=_retry_after_s(response))

    if response.status_code == 400:
        # Open-Meteo rejected the POST: send the same parameters as a GET, which
        # takes fewer points per request.
        if len(points) > WEATHER_GET_CHUNK:
            values: list[HourlySeries] = []
            for index in range(0, len(points), WEATHER_GET_CHUNK):
                values.extend(
                    _fetch_chunk(
                        base,
                        points[index : index + WEATHER_GET_CHUNK],
                        start,
                        end,
                        relay_key=relay_key,
                    )
                )
            return values
        logger.warning(
            "The weather request was rejected as a POST (HTTP %s). Sending it again as a GET.",
            response.status_code,
        )
        try:
            response = _request("GET", url, params=params, headers=headers)
        except requests.RequestException as exc:
            raise PlannerError("weather_unavailable") from exc

    if response.status_code != 200:
        logger.warning(
            "The weather request failed (HTTP %s). Reporting the weather as unavailable.",
            response.status_code,
        )
        raise PlannerError("weather_unavailable")
    return _decode(response)


def fetch_hourly(
    points: Iterable[tuple[float, float]], start: datetime, end: datetime
) -> dict[tuple[float, float], HourlySeries]:
    """Fetch hourly weather for unique points, consulting successful cache entries.

    Requests go to the relay at ``OPEN_METEO_BASE_URL`` with ``WEATHER_RELAY_KEY``
    when that address is set, and to Open-Meteo itself when it is not.
    """
    base = os.getenv("OPEN_METEO_BASE_URL") or DIRECT_BASE
    key = os.getenv("WEATHER_RELAY_KEY")
    unique = list(dict.fromkeys(weather_key(point) for point in points))
    result: dict[tuple[float, float], HourlySeries] = {}
    missing: list[tuple[float, float]] = []
    for point in unique:
        cached = cache.get(_point_key(point, start, end))
        if cached is None:
            missing.append(point)
        else:
            result[point] = cached
    for offset in range(0, len(missing), WEATHER_CHUNK):
        chunk = missing[offset : offset + WEATHER_CHUNK]
        series = _fetch_chunk(base, chunk, start, end, relay_key=key)
        if len(series) != len(chunk):
            raise PlannerError("weather_unavailable")
        for point, value in zip(chunk, series, strict=True):
            cache.set(_point_key(point, start, end), value, WEATHER_CACHE_TTL_S)
            result[point] = value
    return result
