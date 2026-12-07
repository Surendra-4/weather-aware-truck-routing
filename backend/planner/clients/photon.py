"""Photon place suggestion client."""

from __future__ import annotations

import requests

from planner.domain.models import Place
from planner.errors import PlannerError

MESSAGE = "Place search is unavailable right now. Please try again shortly."


def suggest(query: str):
    """Return up to six unique Photon suggestions for a query."""
    try:
        response = requests.get(
            "https://photon.komoot.io/api/",
            params={"q": query, "limit": 6, "lang": "en", "bbox": "-168,14,-52,72"},
            headers={"User-Agent": "truck-routing-demo/1.0"},
            timeout=3,
        )
        if response.status_code == 400:
            response = requests.get(
                "https://photon.komoot.io/api/",
                params={"q": query, "limit": 6, "lang": "en"},
                headers={"User-Agent": "truck-routing-demo/1.0"},
                timeout=3,
            )
        if response.status_code != 200:
            raise PlannerError("geocoding_unavailable", MESSAGE)
        features = response.json().get("features", [])
        results, labels = [], set()
        for feature in features:
            props = feature.get("properties", {})
            name = props.get("name") or " ".join(
                str(props.get(k, "")).strip() for k in ("housenumber", "street") if props.get(k)
            )
            values = [name, props.get("city"), props.get("state"), props.get("country")]
            label = ", ".join(
                dict.fromkeys(
                    str(value).strip() for value in values if value and str(value).strip()
                )
            )
            coords = feature.get("geometry", {}).get("coordinates", [])
            if props.get("countrycode") and props["countrycode"].upper() not in {
                "US",
                "CA",
                "MX",
            }:
                continue
            if label and label not in labels and len(coords) == 2:
                labels.add(label)
                results.append(Place(label, float(coords[1]), float(coords[0])))
        return results[:6]
    except PlannerError:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise PlannerError("geocoding_unavailable", MESSAGE) from exc


suggest_photon = suggest
