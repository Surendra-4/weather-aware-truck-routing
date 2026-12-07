"""Location suggestion orchestration."""

from __future__ import annotations

from django.core.cache import cache

from planner.clients import photon, tomtom
from planner.errors import PlannerError

MESSAGE = "Place search is unavailable right now. Please try again shortly."


def suggest(query: str) -> dict:
    """Prefer Photon suggestions and fall back to TomTom when necessary."""
    normalized = query.strip().lower()
    key = f"suggest:{normalized}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    photon_failed = False
    try:
        places = photon.suggest(normalized)
    except PlannerError:
        places = []
        photon_failed = True
    if places:
        result = {
            "query": query.strip(),
            "source": "photon",
            "results": [_place(p) for p in places],
        }
        cache.set(key, result, 600)
        return result
    try:
        places = tomtom.geocode_tomtom(normalized)
    except PlannerError as exc:
        if photon_failed:
            raise PlannerError("geocoding_unavailable", MESSAGE) from exc
        result = {"query": query.strip(), "source": "photon", "results": []}
        return result
    result = {
        "query": query.strip(),
        "source": "tomtom",
        "results": [_place(p) for p in places[:6]],
    }
    cache.set(key, result, 600)
    return result


def _place(place):
    return {"label": place.label, "lat": round(place.lat, 5), "lon": round(place.lon, 5)}


def suggest_places(query: str):
    """Compatibility helper returning typed places and provider source."""
    result = suggest(query)
    from planner.domain.models import Place

    return [Place(item["label"], item["lat"], item["lon"]) for item in result["results"]], result[
        "source"
    ]
