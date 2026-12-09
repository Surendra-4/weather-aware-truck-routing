"""Place suggestions: TomTom first, Photon when TomTom cannot answer."""

from __future__ import annotations

import hashlib
import logging

from django.core.cache import cache

from planner.clients import photon, tomtom
from planner.domain.constants import SUGGEST_CACHE_TTL_S
from planner.domain.models import Place
from planner.errors import PlannerError

logger = logging.getLogger(__name__)


def suggest(query: str) -> tuple[str, list[Place]]:
    """Return the provider that answered ("tomtom" or "photon") and its places.

    TomTom with results wins: it answers in a fraction of a second and ranks
    towns by size. If it has none or fails, Photon is asked, which is free of
    any quota but takes seconds. If TomTom simply had no matches and Photon
    fails, the answer is an empty list. Only when both providers fail is
    ``geocoding_unavailable`` raised. An answer is cached unless it is empty
    and a provider was failing when it was given; an error is never cached.

    The page finds cities in a list of its own and asks here only for what
    that list does not hold, so this is called for addresses and small towns.
    """
    normalized = query.strip().lower()
    # Hashed, because a cache key may not contain spaces or commas.
    key = "suggest:" + hashlib.sha256(normalized.encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached

    tomtom_failed = False
    try:
        places = tomtom.suggest(normalized)
    except PlannerError as error:
        logger.warning("TomTom place search failed (%s). Asking Photon.", error.code)
        places = []
        tomtom_failed = True
    if places:
        result = ("tomtom", places)
    else:
        try:
            result = ("photon", photon.suggest(normalized))
        except PlannerError as error:
            if tomtom_failed:
                raise
            logger.warning(
                "Photon place search failed (%s) after TomTom found nothing. Answering no places.",
                error.code,
            )
            return "tomtom", []
    # Photon finding nothing while TomTom was failing is not kept: TomTom may
    # know the place once it answers again.
    if result[1] or not tomtom_failed:
        cache.set(key, result, SUGGEST_CACHE_TTL_S)
    return result
