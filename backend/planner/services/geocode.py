"""Place suggestions: Photon first, TomTom when Photon cannot answer."""

from __future__ import annotations

import hashlib
import logging

from django.core.cache import cache

from planner.clients import photon, tomtom
from planner.domain.constants import SUGGEST_CACHE_TTL_S, SUGGEST_LIMIT
from planner.domain.models import Place
from planner.errors import PlannerError

logger = logging.getLogger(__name__)


def suggest(query: str) -> tuple[str, list[Place]]:
    """Return the provider that answered ("photon" or "tomtom") and its places.

    Photon with results wins. If Photon has none or fails, TomTom is asked. If
    Photon simply had no matches and TomTom fails, the answer is an empty list.
    Only when both providers fail is ``geocoding_unavailable`` raised. Answers
    from a working provider are cached; failures are not.
    """
    normalized = query.strip().lower()
    # Hashed, because a cache key may not contain spaces or commas.
    key = "suggest:" + hashlib.sha256(normalized.encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    photon_failed = False
    try:
        places = photon.suggest(normalized)
    except PlannerError as error:
        logger.warning("Photon place search failed (%s). Asking TomTom.", error.code)
        places = []
        photon_failed = True
    if places:
        result = ("photon", places)
    else:
        try:
            result = ("tomtom", tomtom.geocode(normalized)[:SUGGEST_LIMIT])
        except PlannerError as error:
            if photon_failed:
                raise
            logger.warning(
                "TomTom place search failed (%s) after Photon found nothing. Answering no places.",
                error.code,
            )
            return "photon", []
    cache.set(key, result, SUGGEST_CACHE_TTL_S)
    return result
