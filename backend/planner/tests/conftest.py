"""Shared fixtures for planner tests."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """Clear the in-memory cache before and after every test."""
    cache.clear()
    yield
    cache.clear()
