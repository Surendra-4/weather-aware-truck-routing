"""Photon place suggestions (no key needed)."""

from __future__ import annotations

import requests

from planner.domain.constants import SUGGEST_LIMIT
from planner.domain.models import Place
from planner.errors import PlannerError

URL = "https://photon.komoot.io/api/"
TIMEOUT_S = 3
HEADERS = {"User-Agent": "truck-routing-demo/1.0"}
# West, south, east, north: North America.
BBOX = "-168,14,-52,72"
COUNTRIES = {"US", "CA", "MX"}


def _label(properties: dict) -> str:
    """Join a place's distinct parts: name (or house number and street), city, state, country."""
    name = properties.get("name") or " ".join(
        str(properties[key]).strip() for key in ("housenumber", "street") if properties.get(key)
    )
    parts = (name, properties.get("city"), properties.get("state"), properties.get("country"))
    return ", ".join(
        dict.fromkeys(str(part).strip() for part in parts if part and str(part).strip())
    )


def suggest(query: str) -> list[Place]:
    """Return up to six distinct suggestions in North America for a query."""
    params = {"q": query, "limit": SUGGEST_LIMIT, "lang": "en", "bbox": BBOX}
    try:
        response = requests.get(URL, params=params, headers=HEADERS, timeout=TIMEOUT_S)
        if response.status_code == 400:
            # Photon rejected the bounding box: ask without it and filter by country below.
            del params["bbox"]
            response = requests.get(URL, params=params, headers=HEADERS, timeout=TIMEOUT_S)
        if response.status_code != 200:
            raise PlannerError("geocoding_unavailable")
        features = response.json().get("features") or []
    except (requests.RequestException, ValueError, AttributeError) as error:
        raise PlannerError("geocoding_unavailable") from error

    places: list[Place] = []
    seen: set[str] = set()
    for feature in features:
        properties = feature.get("properties") or {}
        country = str(properties.get("countrycode") or "").upper()
        if country and country not in COUNTRIES:
            continue
        label = _label(properties)
        coordinates = (feature.get("geometry") or {}).get("coordinates") or []
        if not label or label in seen or len(coordinates) != 2:
            continue
        seen.add(label)
        # GeoJSON order is [longitude, latitude].
        places.append(Place(label, float(coordinates[1]), float(coordinates[0])))
    return places[:SUGGEST_LIMIT]
