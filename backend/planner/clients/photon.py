"""Photon place suggestions (no key needed)."""

from __future__ import annotations

import logging
import unicodedata

import requests

from planner.domain.constants import SUGGEST_COUNTRIES, SUGGEST_LIMIT
from planner.domain.models import Place
from planner.errors import PlannerError

logger = logging.getLogger(__name__)

URL = "https://photon.komoot.io/api/"
TIMEOUT_S = 3
HEADERS = {"User-Agent": "truck-routing-demo/1.0"}
# West, south, east, north: North America.
BBOX = "-168,14,-52,72"
# Photon is asked for more than is shown, because some of what it finds is dropped.
ASK_FOR = 12
# Photon's kinds of result that are not somewhere a truck is routed to: a county
# or a state is a point in the middle of an area, and "other" is rivers and bays.
NOT_DESTINATIONS = {"county", "state", "country", "other"}


def _label(properties: dict) -> str:
    """Join a place's distinct parts: name (or house number and street), city, state, country."""
    name = properties.get("name") or " ".join(
        str(properties[key]).strip() for key in ("housenumber", "street") if properties.get(key)
    )
    parts = (name, properties.get("city"), properties.get("state"), properties.get("country"))
    return ", ".join(
        dict.fromkeys(str(part).strip() for part in parts if part and str(part).strip())
    )


def _folded(text: str) -> str:
    """Return text as it is compared: lower case, without accents."""
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def suggest(query: str) -> list[Place]:
    """Return up to six distinct suggestions in North America for a query.

    Places whose label begins with the query come first, each group in Photon's
    own order: Photon matches loosely, and what was typed is the best clue.
    """
    params = {"q": query, "limit": ASK_FOR, "lang": "en", "bbox": BBOX}
    try:
        response = requests.get(URL, params=params, headers=HEADERS, timeout=TIMEOUT_S)
        if response.status_code == 400:
            # Photon rejected the bounding box: ask without it and filter by country below.
            logger.warning("Photon answered HTTP 400. Asking again without the bounding box.")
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
        if country and country not in SUGGEST_COUNTRIES:
            continue
        if properties.get("type") in NOT_DESTINATIONS:
            continue
        label = _label(properties)
        coordinates = (feature.get("geometry") or {}).get("coordinates") or []
        if not label or label in seen or len(coordinates) != 2:
            continue
        seen.add(label)
        # GeoJSON order is [longitude, latitude].
        places.append(Place(label, float(coordinates[1]), float(coordinates[0])))
    typed = _folded(query)
    # A stable sort: within each group Photon's order is kept.
    places.sort(key=lambda place: not _folded(place.label).startswith(typed))
    return places[:SUGGEST_LIMIT]
