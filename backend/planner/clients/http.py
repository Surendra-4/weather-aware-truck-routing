"""HTTP helpers for provider clients."""

from __future__ import annotations

from typing import Any

import requests


def request(method: str, url: str, *, timeout: float, **kwargs: Any) -> requests.Response:
    """Make a request while suppressing credentials and provider URLs in errors."""
    try:
        return requests.request(method, url, timeout=timeout, **kwargs)
    except requests.Timeout as exc:
        raise TimeoutError("provider timeout") from exc
    except requests.RequestException as exc:
        raise ConnectionError("provider request failed") from exc
