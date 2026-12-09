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
from urllib.parse import quote

import requests

TOMTOM = "https://api.tomtom.com"
OPEN_METEO = "https://api.open-meteo.com"
PHOTON = "https://photon.komoot.io/api/"
STYLE_URL = "https://tiles.openfreemap.org/styles/positron"


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _hour(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M")


def _summary(name: str, ok: bool, details: str) -> None:
    print(f"{name}: {'PASS' if ok else 'FAIL'} ({details})")


def check_tomtom_route(*, long_route: bool = False, alternatives: int = 2) -> tuple[bool, str]:
    key = _env("TOMTOM_API_KEY")
    if not key:
        return False, "TOMTOM_API_KEY is missing"
    if long_route:
        origin, destination = (40.7128, -74.0060), (34.0522, -118.2437)
    else:
        origin, destination = (41.8756, -87.6244), (39.7392, -104.9849)
    depart = datetime.now(UTC) + timedelta(hours=2)
    path = f"{origin[0]:.5f},{origin[1]:.5f}:{destination[0]:.5f},{destination[1]:.5f}"
    params = [
        ("key", key),
        ("maxAlternatives", alternatives),
        ("travelMode", "truck"),
        ("vehicleCommercial", "true"),
        ("vehicleWeight", round((42_000 + 35_000) * 0.45359237)),
        ("departAt", depart.isoformat()),
        ("traffic", "true"),
        ("routeType", "fastest"),
        ("routeRepresentation", "polyline"),
        ("extendedRouteRepresentation", "travelTime"),
        ("extendedRouteRepresentation", "distance"),
    ]
    started = time.monotonic()
    try:
        # Streaming separates TomTom's own computing (until the first byte)
        # from the download of the geometry.
        response = requests.get(
            f"{TOMTOM}/routing/1/calculateRoute/{path}/json",
            timeout=30,
            params=params,
            stream=True,
        )
        first_byte = time.monotonic() - started
        content = response.content
        wire_kb = response.raw.tell() / 1024
        body = response.json()
    except (requests.RequestException, ValueError):
        # Here and in every check below, a failed request is reported without
        # its exception: the exception's text can hold the URL, and a TomTom
        # URL carries the API key.
        return long_route, f"status=error, seconds={time.monotonic() - started:.1f}"
    elapsed = time.monotonic() - started
    routes = body.get("routes", []) if isinstance(body, dict) else []
    transfer = (
        f"first_byte={first_byte:.1f}, download_kb={wire_kb:.0f}, json_kb={len(content) / 1024:.0f}"
    )
    if long_route or alternatives != 2:
        return True, (
            f"status={response.status_code}, routes={len(routes)}, {transfer}, "
            f"seconds={elapsed:.1f}"
        )
    if response.status_code != 200 or not routes:
        return False, f"status={response.status_code}, routes={len(routes)}, seconds={elapsed:.1f}"
    first = routes[0] if isinstance(routes[0], dict) else {}
    points = sum(len(leg.get("points", [])) for leg in first.get("legs", []))
    progress = len(first.get("progress") or [])
    duration = first.get("summary", {}).get("travelTimeInSeconds")
    ok = bool(points and duration is not None)
    return ok, (
        f"routes={len(routes)}, points={points}, progress={progress}, {transfer}, "
        f"seconds={elapsed:.1f}"
    )


def check_photon() -> tuple[bool, str]:
    params = {"q": "chica", "limit": 6, "lang": "en", "bbox": "-168,14,-52,72"}
    started = time.monotonic()
    try:
        response = requests.get(
            PHOTON,
            timeout=3,
            params=params,
            headers={"User-Agent": "truck-routing-demo/1.0"},
        )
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


SUGGEST_QUERIES = ("chi", "chic", "new y", "los an", "san f", "dal", "1600 pennsylvania ave")
PLACE_LAYERS = ("city", "locality", "district", "county", "state")


def _photon_labels(query: str, **extra) -> tuple[float, list[str]]:
    """Ask Photon for places in North America. Return the seconds it took and what it found."""
    params: list[tuple[str, str]] = [
        ("q", query),
        ("limit", str(extra.pop("limit", 6))),
        ("lang", "en"),
        ("bbox", "-168,14,-52,72"),
    ]
    params += [("layer", layer) for layer in extra.pop("layers", ())]
    started = time.monotonic()
    response = requests.get(
        PHOTON, timeout=10, params=params, headers={"User-Agent": "truck-routing-demo/1.0"}
    )
    seconds = time.monotonic() - started
    labels = []
    for feature in response.json().get("features", []):
        props = feature.get("properties") or {}
        kind = f"{props.get('type')}/{props.get('osm_value')}"
        name = props.get("name") or props.get("street") or ""
        labels.append(f"{name}, {props.get('state') or props.get('country')} [{kind}]")
    return seconds, labels


def _tomtom_labels(query: str) -> tuple[float, list[str]]:
    """Ask TomTom's search-as-you-type for places. Return the seconds it took and what it found."""
    started = time.monotonic()
    response = requests.get(
        f"{TOMTOM}/search/2/search/{quote(query, safe='')}.json",
        timeout=10,
        params={
            "key": _env("TOMTOM_API_KEY"),
            "typeahead": "true",
            "limit": 6,
            "countrySet": "US,CA,MX",
            # Places and addresses, no shops or sights.
            "idxSet": "Geo,PAD,Addr,Str",
        },
    )
    seconds = time.monotonic() - started
    labels = []
    for result in response.json().get("results", []):
        address = result.get("address") or {}
        labels.append(
            f"{address.get('freeformAddress')} [{result.get('entityType') or result.get('type')}]"
        )
    return seconds, labels


def compare_suggestions() -> int:
    """Print what each place search answers for a few half-typed names, and how fast.

    For choosing parameters by eye. Nothing is checked, and no URL is printed.
    """
    for query in SUGGEST_QUERIES:
        print(f"\n{query!r}")
        try:
            for name, (seconds, labels) in (
                ("photon as used", _photon_labels(query)),
                ("photon, places only", _photon_labels(query, layers=PLACE_LAYERS, limit=10)),
                ("tomtom typeahead", _tomtom_labels(query)),
            ):
                print(f"  {name} ({seconds:.2f} s): " + " | ".join(labels))
        except (requests.RequestException, ValueError):
            print("  request failed")
    return 0


def check_geocode() -> tuple[bool, str]:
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
                "limit": 10,
                "countrySet": "US,CA,MX",
                "idxSet": "Geo,PAD,Addr,Str",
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
        ("tomtom_geocode", check_geocode),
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
            ok for name, ok, _ in checks if name in {"tomtom_route", "tomtom_geocode", "open_meteo"}
        )
        else 1
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--relay", action="store_true", help="run only the Cloudflare relay check")
    parser.add_argument(
        "--route-timing",
        action="store_true",
        help="time TomTom alone: both trips, with two alternatives and with none",
    )
    parser.add_argument(
        "--suggest",
        action="store_true",
        help="print what Photon and TomTom answer for half-typed place names, and how fast",
    )
    args = parser.parse_args()
    if args.suggest:
        return compare_suggestions()
    if args.route_timing:
        for long_route in (False, True):
            for alternatives in (2, 0):
                ok, details = check_tomtom_route(long_route=long_route, alternatives=alternatives)
                name = f"tomtom_route{'_long' if long_route else ''}_alternatives_{alternatives}"
                _summary(name, ok, details)
        return 0
    if args.relay:
        ok, details = check_relay()
        _summary("relay", ok, details)
        return 0 if ok else 1
    return run_all()


if __name__ == "__main__":
    sys.exit(main())
