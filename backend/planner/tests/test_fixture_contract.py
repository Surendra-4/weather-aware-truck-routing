"""The committed browser-test fixtures must match what the services produce (PLAN.md M4.4)."""

import json

from scripts.dump_fixtures import OUT, build


def test_committed_fixtures_match_the_services():
    routes_payload, plan_payload, heatmap_payload = build()

    assert json.loads((OUT / "routes.json").read_text()) == routes_payload
    assert json.loads((OUT / "plan.json").read_text()) == plan_payload
    assert json.loads((OUT / "heatmap.json").read_text()) == heatmap_payload


def test_plan_fixture_has_what_the_browser_tests_rely_on():
    routes_payload, plan_payload, heatmap_payload = build()

    routes = {route["id"]: route for route in plan_payload["routes"]}
    assert sorted(routes) == ["A", "B", "C"]
    # A Severe stretch on one route only, and a recommended route that is not A.
    assert routes["B"]["summary"]["miles_by_level"]["severe"] > 0
    assert routes["A"]["summary"]["worst_level"] == "low"
    assert plan_payload["recommendation"]["route_id"] == "C"
    # The heatmap changes from hour to hour, so a slider test can see it move.
    first_hour = [row[0] for row in heatmap_payload["severity"]]
    second_hour = [row[1] for row in heatmap_payload["severity"]]
    assert first_hour != second_hour
    assert len(heatmap_payload["severity"]) == len(plan_payload["heatmap"]["points"])
    # The routes shown during the wait are the routes of the plan.
    assert [route["id"] for route in routes_payload["routes"]] == sorted(routes)
    assert routes_payload["forecast_start"] == plan_payload["heatmap"]["start"]
