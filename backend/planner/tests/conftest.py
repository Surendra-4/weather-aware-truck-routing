"""Shared fixtures for planner tests."""

import pytest
import responses
from django.core.cache import cache

from planner.tests.fakes import TOMTOM_KEY


@pytest.fixture(autouse=True)
def clear_cache():
    """Clear the in-memory cache before and after every test."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api():
    """Mock every HTTP call. A request nothing was registered for cannot reach a provider."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture
def api_key(monkeypatch):
    """Give the TomTom client a key that is not the real one from ``.env``."""
    monkeypatch.setenv("TOMTOM_API_KEY", TOMTOM_KEY)
