#!/usr/bin/env python3
"""Check a running copy of the app end to end with real providers (PLAN.md M4.4).

    python backend/scripts/check_live.py http://127.0.0.1:8000
    python backend/scripts/check_live.py https://<app-domain>

It searches for an address twice, to see the second answer come from a cache.
Then it does what the page does for Chicago to Denver at 25 miles: asks for
the routes ahead of the plan, asks for the plan as a stream and then for its
heatmap. Then it plans New York to Los Angeles at 10 miles as one JSON
document. That is six requests, on purpose: the hosting provider treats a
burst of requests from one address as an attack. It needs no key, because the
server holds them. It exits non-zero if a check fails.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
import time
import zlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import requests

TIMEOUT_S = 120
MAX_WAIT_S = 70
STREAM_TYPE = "application/x-ndjson"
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


def post(
    base: str, path: str, body: dict, *, may_wait: bool = True
) -> tuple[dict, requests.Response, float]:
    """Post JSON and return the parsed answer, the response and the seconds it took.

    When a provider is busy the API says how long to wait. Like the page, this
    waits that long and asks once more: Open-Meteo allows 600 points a minute,
    and the trips planned here use more than that between them.
    """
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
    if may_wait and wait_s and wait_s <= MAX_WAIT_S:
        print(f"  {error.get('code')}: waiting {wait_s} s as asked, then trying once more")
        time.sleep(wait_s + 1)
        return post(base, path, body, may_wait=False)
    raise CheckFailed(
        f"{path}: HTTP {response.status_code} {error.get('code')}: {error.get('message')}"
    )


def plan_body(origin: str, destination: str, interval: int, load_lb: int) -> dict:
    depart_at = (datetime.now(UTC) + timedelta(hours=2)).replace(microsecond=0)
    return {
        "origin": PLACES[origin],
        "destination": PLACES[destination],
        "depart_at": depart_at.isoformat(),
        "load_lb": load_lb,
        "interval_mi": interval,
    }


def check_suggest(base: str) -> None:
    """Search for an address, which the page cannot answer from its own city list, twice."""
    for attempt in ("first", "again"):
        started = time.monotonic()
        response = requests.get(
            f"{base}/api/geocode/suggest", params={"q": "1600 pennsylvania ave"}, timeout=TIMEOUT_S
        )
        seconds = time.monotonic() - started
        require(response.status_code == 200, f"/api/geocode/suggest: HTTP {response.status_code}")
        places = response.json()["results"]
        require(bool(places), "the address search found nothing")
        require(all(-90 <= place["lat"] <= 90 for place in places), "a place has no position")
        print(
            f"address search, {attempt}: {seconds:.2f} s, {len(places)} places,"
            f" cache {response.headers.get('x-vercel-cache', 'not a hosted answer')},"
            f" Cache-Control {response.headers.get('Cache-Control', 'not sent')!r}"
        )


def check_prepare(base: str, body: dict) -> None:
    """Ask for a trip's routes ahead of its plan, as the page does once both places are chosen."""
    started = time.monotonic()
    response = requests.post(f"{base}/api/plan/prepare", json=body, timeout=TIMEOUT_S)
    require(response.status_code == 204, f"/api/plan/prepare: HTTP {response.status_code}")
    print(f"routes prepared ahead of the plan in {time.monotonic() - started:.1f} s")


def lines_as_they_arrive(response: requests.Response) -> Iterator[bytes]:
    """Yield each line of a streamed answer at the moment its last byte arrives.

    The bytes are read as the network delivers them and unpacked here.
    ``requests`` would wait for a full buffer first, and report the routes
    only once the plan had come in behind them.
    """
    unpack = None
    if response.headers.get("Content-Encoding") == "gzip":
        unpack = zlib.decompressobj(wbits=zlib.MAX_WBITS | 16).decompress
    pending = b""
    while data := response.raw.read1(65536, decode_content=False):
        pending += unpack(data) if unpack else data
        *lines, pending = pending.split(b"\n")
        yield from (line for line in lines if line)
    if pending:
        yield pending


def stream_plan(base: str, body: dict, *, may_wait: bool = True) -> tuple[dict, str, int, float]:
    """Ask for a plan as a stream. Return the plan, its timing, its size and the seconds it took.

    It also checks that the routes arrive as a line of their own, ahead of the plan.
    """
    started = time.monotonic()
    response = requests.post(
        f"{base}/api/plan",
        json=body,
        timeout=TIMEOUT_S,
        stream=True,
        headers={"Accept": STREAM_TYPE},
    )
    require(response.status_code == 200, f"/api/plan as a stream: HTTP {response.status_code}")
    kind = response.headers.get("Content-Type", "")
    require(kind.startswith(STREAM_TYPE), f"/api/plan as a stream answered {kind!r}")
    arrived, lines = [], []
    for line in lines_as_they_arrive(response):
        arrived.append(time.monotonic() - started)
        lines.append(json.loads(line))
    seconds = time.monotonic() - started
    require([line["event"] for line in lines[:1]] == ["routes"], "the first line is not the routes")
    require(len(lines) == 2, f"{len(lines)} lines in the stream, expected 2")
    found, last = lines
    if last["event"] == "error":
        error = last["error"]
        wait_s = error.get("retry_after_s")
        if may_wait and wait_s and wait_s <= MAX_WAIT_S:
            print(f"  {error.get('code')}: waiting {wait_s} s as asked, then trying once more")
            time.sleep(wait_s + 1)
            return stream_plan(base, body, may_wait=False)
        raise CheckFailed(f"/api/plan as a stream: {error.get('code')}: {error.get('message')}")
    require(last["event"] == "plan", f"the last line is {last['event']!r}")
    require(
        [route["id"] for route in found["routes"]]
        == sorted(r["id"] for r in last["plan"]["routes"]),
        "the routes shown first are not the routes of the plan",
    )
    ahead_ms = (arrived[1] - arrived[0]) * 1000
    print(
        f"  stream: {len(found['routes'])} routes and {found['checkpoints']} checkpoints"
        f" at {arrived[0]:.2f} s, the plan {ahead_ms:.0f} ms later"
    )
    # The server read the weather between the two lines, so the plan cannot
    # honestly arrive sooner after the routes than that took.
    weather_ms = float(re.search(r"weather;dur=(\d+)", last["timing"]).group(1))
    if weather_ms >= 100 and ahead_ms < weather_ms / 2:
        # Not a failure of the plan, but the page then shows no progress: say so.
        print("  WARNING: both lines arrived together. Something on the way buffers the stream.")
    size = len(gzip.compress(json.dumps(last["plan"]).encode()))
    return last["plan"], last["timing"], size, seconds


def check_plan(base: str, body: dict, *, streamed: bool) -> dict:
    """Plan one trip and check that the answer is complete."""
    origin = body["origin"]["label"].split(",")[0]
    destination = body["destination"]["label"].split(",")[0]
    interval, load_lb = body["interval_mi"], body["load_lb"]
    if streamed:
        plan, timing, size, seconds = stream_plan(base, body)
    else:
        plan, response, seconds = post(base, "/api/plan", body)
        timing = response.headers.get("Server-Timing", "not sent")
        size = len(gzip.compress(response.content))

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

    sampling = plan["sampling"]
    print(
        f"{origin} to {destination} at {interval} miles: {seconds:.1f} s,"
        f" {size / 1000:.0f} KB gzipped"
    )
    print(f"  Server-Timing: {timing}")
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
        check_suggest(base)
        medium_trip = plan_body("Chicago", "Denver", interval=25, load_lb=42_000)
        check_prepare(base, medium_trip)
        medium = check_plan(base, medium_trip, streamed=True)
        check_heatmap(base, medium)
        long_trip = check_plan(
            base, plan_body("New York", "Los Angeles", interval=10, load_lb=42_000), streamed=False
        )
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
