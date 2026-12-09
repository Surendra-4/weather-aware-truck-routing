#!/usr/bin/env python3
"""Check a running copy of the app end to end with real providers (PLAN.md M4.4).

    python backend/scripts/check_live.py http://127.0.0.1:8000
    python backend/scripts/check_live.py https://<app-domain>

It plans Chicago to Denver at 25 miles and asks for its heatmap, then plans
New York to Los Angeles at 10 miles. That is three requests, on purpose: the
hosting provider treats a burst of requests from one address as an attack.
It needs no key, because the server holds them. It exits non-zero if a check fails.
"""

from __future__ import annotations

import gzip
import sys
import time
from datetime import UTC, datetime, timedelta

import requests

TIMEOUT_S = 120
MAX_WAIT_S = 70
LEVELS = {"low", "moderate", "high", "severe", "no_travel"}
PLACES = {
    "Chicago": {"label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244},
    "Denver": {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9849},
    "New York": {"label": "New York, NY", "lat": 40.7128, "lon": -74.0060},
    "Los Angeles": {"label": "Los Angeles, CA", "lat": 34.0522, "lon": -118.2437},
}


class CheckFailed(Exception):
    """A response did not look like a complete, correct answer."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


def post(base: str, path: str, body: dict) -> tuple[dict, requests.Response, float]:
    """Post JSON and return the parsed answer, the response and the seconds it took.

    When a provider is busy the API says how long to wait. Like the page, this
    waits that long and asks once more: Open-Meteo allows 600 points a minute,
    and the trips planned here use more than that between them.
    """
    for attempt in (1, 2):
        started = time.monotonic()
        response = requests.post(f"{base}{path}", json=body, timeout=TIMEOUT_S)
        seconds = time.monotonic() - started
        try:
            data = response.json()
        except ValueError:
            raise CheckFailed(
                f"{path}: HTTP {response.status_code} with a body that is not JSON"
            ) from None
        if response.status_code == 200:
            return data, response, seconds
        error = data.get("error", {}) if isinstance(data, dict) else {}
        wait_s = error.get("retry_after_s")
        if attempt == 1 and wait_s and wait_s <= MAX_WAIT_S:
            print(f"  {error.get('code')}: waiting {wait_s} s as asked, then trying once more")
            time.sleep(wait_s + 1)
            continue
        raise CheckFailed(
            f"{path}: HTTP {response.status_code} {error.get('code')}: {error.get('message')}"
        )
    raise CheckFailed(f"{path}: no answer")


def check_plan(base: str, origin: str, destination: str, interval: int, load_lb: int) -> dict:
    """Plan one trip and check that the answer is complete."""
    depart_at = (datetime.now(UTC) + timedelta(hours=2)).replace(microsecond=0)
    body = {
        "origin": PLACES[origin],
        "destination": PLACES[destination],
        "depart_at": depart_at.isoformat(),
        "load_lb": load_lb,
        "interval_mi": interval,
    }
    plan, response, seconds = post(base, "/api/plan", body)

    routes = plan["routes"]
    warned = any("distinct route" in warning for warning in plan["warnings"])
    require(len(routes) == 3 or warned, f"{len(routes)} routes and no warning about it")
    for route in routes:
        require(len(route["checkpoints"]) >= 2, f"route {route['id']} has no checkpoints")
        total = sum(route["summary"]["miles_by_level"].values())
        require(
            abs(total - route["distance_mi"]) <= 0.5,
            f"route {route['id']}: miles by level add up to {total}, not {route['distance_mi']}",
        )
        for checkpoint in route["checkpoints"]:
            weather, risk = checkpoint["weather"], checkpoint["risk"]
            complete = all(
                isinstance(weather[key], (int, float))
                for key in ("wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr")
            )
            require(complete, f"route {route['id']} mile {checkpoint['mile']} has no weather")
            require(risk["level"] in LEVELS, f"unknown level {risk['level']!r}")
    recommended = [route["id"] for route in routes if route["recommended"]]
    require(recommended == [plan["recommendation"]["route_id"]], "no single recommended route")

    size_kb = len(gzip.compress(response.content)) / 1000
    sampling = plan["sampling"]
    print(
        f"{origin} to {destination} at {interval} miles: {seconds:.1f} s, {size_kb:.0f} KB gzipped"
    )
    print(f"  Server-Timing: {response.headers.get('Server-Timing', 'not sent')}")
    print(
        f"  sampled every {sampling['interval_mi']} miles"
        + (" (stepped up)" if sampling["adjusted"] else "")
        + f"; {len(routes)} routes; recommended {recommended[0]}"
        + f" ({plan['recommendation']['decided_by']})"
    )
    for route in routes:
        print(
            f"  route {route['id']}: {route['distance_mi']} mi, {route['duration_s'] / 3600:.1f} h,"
            f" {len(route['checkpoints'])} checkpoints, worst {route['summary']['worst_level']}"
        )
    # The windiest checkpoint, to compare with the brief's table by hand.
    route, checkpoint = max(
        ((route, checkpoint) for route in routes for checkpoint in route["checkpoints"]),
        key=lambda pair: pair[1]["weather"]["effective_wind_mph"],
    )
    weather, risk = checkpoint["weather"], checkpoint["risk"]
    print(
        f"  check by hand: route {route['id']} mile {checkpoint['mile']}, load {load_lb:,} lb:"
        f" wind {weather['wind_mph']}, gust {weather['gust_mph']}, rain {weather['rain_in_hr']},"
        f" snow {weather['snow_in_hr']} -> {risk['level']}"
        + (f" (load rule {risk['load_rule']})" if risk["load_rule"] else "")
    )
    return plan


def check_heatmap(base: str, plan: dict) -> None:
    """Ask for a plan's heatmap and check its shape."""
    grid = plan["heatmap"]
    body = {
        "start": grid["start"],
        "hours": grid["hours"],
        "load_lb": plan["trip"]["load_lb"],
        "points": grid["points"],
    }
    heatmap, _, seconds = post(base, "/api/heatmap", body)
    rows = heatmap["severity"]
    require(len(rows) == len(grid["points"]), "one severity row per grid point is expected")
    require(all(len(row) == 49 for row in rows), "49 hourly values per point are expected")
    require(all(0 <= value <= 1 for row in rows for value in row), "severity must be from 0 to 1")
    require(len(heatmap["times"]) == 49, "49 timestamps are expected")
    highest = max(value for row in rows for value in row)
    print(
        f"  heatmap: {len(rows)} cells of {grid['cell_size_m'] / 1000:.0f} km x 49 hours"
        f" in {seconds:.1f} s, highest severity {highest}"
    )


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    base = sys.argv[1].rstrip("/")
    try:
        medium = check_plan(base, "Chicago", "Denver", interval=25, load_lb=42_000)
        check_heatmap(base, medium)
        long_trip = check_plan(base, "New York", "Los Angeles", interval=10, load_lb=42_000)
        require(long_trip["sampling"]["adjusted"], "the long trip should step its interval up")
    except CheckFailed as failure:
        print(f"FAIL: {failure}")
        return 1
    except requests.RequestException as failure:
        print(f"FAIL: could not reach {base} ({type(failure).__name__})")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
