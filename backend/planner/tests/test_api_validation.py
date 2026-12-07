from datetime import UTC, datetime, timedelta

from django.test import Client


def _payload(**changes):
    value = {
        "origin": {"label": "Chicago", "lat": 41.8756, "lon": -87.6244},
        "destination": {"label": "Denver", "lat": 39.7392, "lon": -104.9849},
        "depart_at": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "load_lb": 42_000,
        "interval_mi": 25,
    }
    value.update(changes)
    return value


def test_plan_rejects_invalid_fields_without_provider_call():
    client = Client()
    response = client.post(
        "/api/plan", data=_payload(interval_mi=15), content_type="application/json"
    )
    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "invalid_request"
    assert "interval_mi" in body["details"]


def test_plan_rejects_same_location():
    client = Client()
    same = {"label": "Chicago", "lat": 41.8756, "lon": -87.6244}
    response = client.post(
        "/api/plan", data=_payload(origin=same, destination=same), content_type="application/json"
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "same_location"


def test_suggestion_requires_three_characters():
    response = Client().get("/api/geocode/suggest?q=ab")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
