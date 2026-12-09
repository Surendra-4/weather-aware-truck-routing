#!/usr/bin/env python3
"""Ask each outside provider one real question and say whether the answer is usable.

The checks deliberately print compact summaries only. In particular, provider
request URLs and response bodies are never printed because TomTom credentials
are sent as query parameters.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import requests

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from planner.clients import photon  # noqa: E402
from planner.clients.tomtom import SEARCH_ASK_FOR, SEARCH_INDEXES, route_params  # noqa: E402
from planner.domain.constants import SUGGEST_COUNTRIES  # noqa: E402

TOMTOM = "https://api.tomtom.com"
OPEN_METEO = "https://api.open-meteo.com"
STYLE_URL = "https://tiles.openfreemap.org/styles/positron"


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _hour(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M")


def _summary(name: str, ok: bool, details: str) -> None:
    print(f"{name}: {'PASS' if ok else 'FAIL'} ({details})")


def check_tomtom_route(*, long_route: bool = False) -> tuple[bool, str]:
    key = _env("TOMTOM_API_KEY")
    if not key:
        return False, "TOMTOM_API_KEY is missing"
    if long_route:
        origin, destination = (40.7128, -74.0060), (34.0522, -118.2437)
    else:
        origin, destination = (41.8756, -87.6244), (39.7392, -104.9849)
    now = datetime.now(UTC)
    path = f"{origin[0]:.5f},{origin[1]:.5f}:{destination[0]:.5f},{destination[1]:.5f}"
    # The request the app sends for a 42,000 lb load leaving in two hours.
    params = [
        ("key", key),
        *route_params(now + timedelta(hours=2), 42_000, alternatives=2, now=now),
    ]
    started = time.monotonic()
    try:
        response = requests.get(
            f"{TOMTOM}/routing/1/calculateRoute/{path}/json", timeout=30, params=params
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        # Here and in every check below, a failed request is reported without
        # its exception: the exception's text can hold the URL, and a TomTom
        # URL carries the API key.
        return False, f"status=error, seconds={time.monotonic() - started:.1f}"
    elapsed = time.monotonic() - started
    routes = body.get("routes", []) if isinstance(body, dict) else []
    if response.status_code != 200 or not routes:
        return False, f"status={response.status_code}, routes={len(routes)}, seconds={elapsed:.1f}"
    if long_route:
        return True, f"status={response.status_code}, routes={len(routes)}, seconds={elapsed:.1f}"
    first = routes[0] if isinstance(routes[0], dict) else {}
    points = sum(len(leg.get("points", [])) for leg in first.get("legs", []))
    progress = len(first.get("progress") or [])
    duration = first.get("summary", {}).get("travelTimeInSeconds")
    ok = bool(points and duration is not None)
    return ok, f"routes={len(routes)}, points={points}, progress={progress}, seconds={elapsed:.1f}"


def check_photon() -> tuple[bool, str]:
    params = {"q": "chica", "limit": 6, "lang": "en", "bbox": photon.BBOX}
    started = time.monotonic()
    try:
        response = requests.get(photon.URL, timeout=3, params=params, headers=photon.HEADERS)
        body = response.json()
    except (requests.RequestException, ValueError):
        return False, "request failed"
    features = body.get("features", []) if isinstance(body, dict) else []
    properties = sorted((features[0].get("properties") or {}).keys()) if features else []
    labels = []
    for feature in features[:3]:
        props = feature.get("properties") or {}
        labels.append(str(props.get("name") or props.get("city") or ""))
    chicago = any("chicago" in label.lower() for label in labels)
    details = (
        f"status={response.status_code}, properties={','.join(properties) or 'none'}, "
        f"chicago_top3={chicago}, seconds={time.monotonic() - started:.1f}"
    )
    return (
        response.status_code == 200,
        details,
    )


def check_tomtom_search() -> tuple[bool, str]:
    key = _env("TOMTOM_API_KEY")
    if not key:
        return False, "TOMTOM_API_KEY is missing"
    started = time.monotonic()
    try:
        # Half a name, as the app sends it while a driver is typing.
        response = requests.get(
            f"{TOMTOM}/search/2/search/{quote('denv', safe='')}.json",
            timeout=5,
            params={
                "key": key,
                "typeahead": "true",
                "limit": SEARCH_ASK_FOR,
                "countrySet": ",".join(SUGGEST_COUNTRIES),
                "idxSet": SEARCH_INDEXES,
            },
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        return False, "request failed"
    results = body.get("results", []) if isinstance(body, dict) else []
    has_position = any(
        isinstance(item.get("position"), dict) for item in results if isinstance(item, dict)
    )
    return (
        response.status_code == 200 and has_position,
        f"status={response.status_code}, results={len(results)}, "
        f"has_position={has_position}, seconds={time.monotonic() - started:.1f}",
    )


def check_open_meteo() -> tuple[bool, str]:
    started = time.monotonic()
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    points = [(41.8756, -87.6244), (39.7392, -104.9849), (40.0, -100.0)]
    params = {
        "latitude": ",".join(str(lat) for lat, _ in points),
        "longitude": ",".join(str(lon) for _, lon in points),
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": _hour(now),
        "end_hour": _hour(now + timedelta(hours=6)),
    }
    try:
        response = requests.post(f"{OPEN_METEO}/v1/forecast", timeout=20, data=params)
        body = response.json()
    except (requests.RequestException, ValueError):
        return False, "request failed"
    values = body if isinstance(body, list) else [body] if isinstance(body, dict) else []
    names = ("time", "wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
    valid = (
        response.status_code == 200
        and len(values) == 3
        and all(
            isinstance(item, dict)
            and all(
                isinstance(item.get("hourly", {}).get(name), list)
                and len(item["hourly"][name]) == 7
                for name in names
            )
            for item in values
        )
    )
    cost = response.headers.get("X-RateLimit-Cost", "missing")
    return (
        valid,
        f"status={response.status_code}, points={len(values)}, hours=7, "
        f"rate_cost={cost}, seconds={time.monotonic() - started:.1f}",
    )


def check_basemap() -> tuple[bool, str]:
    started = time.monotonic()
    try:
        response = requests.get(STYLE_URL, timeout=10)
        body = response.json()
    except (requests.RequestException, ValueError):
        return False, "request failed"
    fonts: set[str] = set()
    for layer in body.get("layers", []) if isinstance(body, dict) else []:
        text_font = (
            ((layer.get("layout") or {}).get("text-font")) if isinstance(layer, dict) else None
        )
        if isinstance(text_font, list):
            fonts.update(str(font) for font in text_font)
    glyphs = bool(body.get("glyphs")) if isinstance(body, dict) else False
    details = (
        f"status={response.status_code}, glyphs={glyphs}, "
        f"text_fonts={','.join(sorted(fonts)) or 'none'}, "
        f"seconds={time.monotonic() - started:.1f}"
    )
    return (
        response.status_code == 200,
        details,
    )


def check_relay() -> tuple[bool, str]:
    started = time.monotonic()
    relay = _env("RELAY_URL").rstrip("/")
    key = _env("WEATHER_RELAY_KEY")
    if not relay or not key:
        return False, "RELAY_URL and WEATHER_RELAY_KEY are required"
    try:
        health = requests.get(f"{relay}/health", timeout=10)
        no_key = requests.get(
            f"{relay}/v1/forecast",
            timeout=20,
            params={"latitude": "0", "longitude": "0"},
        )
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        params = {
            "latitude": "41.8756,39.7392",
            "longitude": "-87.6244,-104.9849",
            "hourly": "wind_speed_10m",
            "wind_speed_unit": "mph",
            "timezone": "GMT",
            "start_hour": _hour(now),
            "end_hour": _hour(now + timedelta(hours=1)),
        }
        forecast = requests.post(
            f"{relay}/v1/forecast",
            timeout=20,
            data=params,
            headers={"X-Relay-Key": key},
        )
        body = forecast.json()
    except (requests.RequestException, ValueError):
        return False, "request failed"
    values = body if isinstance(body, list) else [body] if isinstance(body, dict) else []
    remaining = forecast.headers.get("x-ratelimit-remaining")
    try:
        # Open-Meteo sends this header as a decimal, for example "598.0".
        quota_ok = float(remaining) > 500
    except (TypeError, ValueError):
        quota_ok = False
    ok = (
        health.status_code == 200
        and health.text == "ok"
        and no_key.status_code == 403
        and forecast.status_code == 200
        and len(values) == 2
        and quota_ok
    )
    return (
        ok,
        (
            f"health={health.status_code}, no_key={no_key.status_code}, "
            f"points={len(values)}, x_ratelimit_remaining={remaining or 'missing'}, "
            f"seconds={time.monotonic() - started:.1f}"
        ),
    )


def run_all() -> int:
    started = time.monotonic()
    checks: list[tuple[str, bool, str]] = []
    for name, function in (
        ("tomtom_route", check_tomtom_route),
        ("tomtom_route_long", lambda: check_tomtom_route(long_route=True)),
        ("photon", check_photon),
        ("tomtom_search", check_tomtom_search),
        ("open_meteo", check_open_meteo),
        ("basemap", check_basemap),
    ):
        ok, details = function()
        checks.append((name, ok, details))
        _summary(name, ok, details)
    print(f"total_seconds={time.monotonic() - started:.1f}")
    return (
        0
        if all(
            ok for name, ok, _ in checks if name in {"tomtom_route", "tomtom_search", "open_meteo"}
        )
        else 1
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--relay", action="store_true", help="run only the Cloudflare relay check")
    args = parser.parse_args()
    if args.relay:
        ok, details = check_relay()
        _summary("relay", ok, details)
        return 0 if ok else 1
    return run_all()


if __name__ == "__main__":
    sys.exit(main())
