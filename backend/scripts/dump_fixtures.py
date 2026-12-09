#!/usr/bin/env python3
"""Generate deterministic plan and heatmap fixtures for browser tests."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()

from planner.domain.models import Place, TripRequest  # noqa: E402
from planner.services.heatmap import heatmap  # noqa: E402
from planner.services.plan_trip import plan_trip  # noqa: E402
from planner.tests.fakes import fake_routes, fake_weather  # noqa: E402
from planner.views import _plan_json  # noqa: E402

NOW = datetime(2026, 12, 8, 20, tzinfo=UTC)
OUT = ROOT / "frontend" / "e2e" / "fixtures"


def build() -> tuple[dict, dict]:
    """Return the plan and heatmap payloads the browser tests are served."""
    request = TripRequest(
        # The fake routes run from (0, 0) to (1, 1), whatever the request says.
        Place("Fixture origin", 0.0, 0.0),
        Place("Fixture destination", 1.0, 1.0),
        NOW,
        42_000,
        25,
    )
    plan = plan_trip(request, now=NOW, fetch_routes=fake_routes, fetch_hourly=fake_weather)
    forecast = heatmap(
        plan.heatmap.start,
        list(plan.heatmap.points),
        request.load_lb,
        fetch_hourly=fake_weather,
    )
    heatmap_payload = {
        "start": forecast["start"].isoformat().replace("+00:00", "Z"),
        "hours": forecast["hours"],
        "times": [item.isoformat().replace("+00:00", "Z") for item in forecast["times"]],
        "severity": forecast["severity"],
    }
    return _plan_json(plan), heatmap_payload


def main() -> None:
    plan_payload, heatmap_payload = build()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "plan.json").write_text(json.dumps(plan_payload, indent=2) + "\n")
    (OUT / "heatmap.json").write_text(json.dumps(heatmap_payload, indent=2) + "\n")


if __name__ == "__main__":
    main()
