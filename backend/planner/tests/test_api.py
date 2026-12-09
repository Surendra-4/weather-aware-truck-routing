"""HTTP endpoints: response shape, validation, the error envelope, throttling."""

import json
import logging
import re
import zlib
from datetime import UTC, datetime, timedelta, timezone

import pytest
from django.test import Client

from planner import errors
from planner.domain.models import (
    Checkpoint,
    HeatmapGrid,
    Place,
    PlanTimings,
    Recommendation,
    RiskAssessment,
    RiskLevel,
    RoutePlan,
    RouteSummary,
    Sampling,
    Segment,
    TripPlan,
    TripRequest,
    WeatherSample,
)
from planner.errors import PlannerError
from planner.services.plan_trip import find_routes, finish_plan, plan_trip
from planner.tests.fakes import fake_routes, fake_weather, load_fixture, raising
from planner.throttles import PlanThrottle, PrepareThrottle

NOW = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
MISSING = object()
CHICAGO = {"label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244}
DENVER = {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9849}
DEPARTURE_WARNING = "The departure time had passed, so the trip is planned from now."
LEVELS = {"low", "moderate", "high", "severe", "no_travel"}

# Status and message of every error code, written out a second time so that a change is noticed.
ERRORS = {
    "invalid_request": (400, "Please check the highlighted fields."),
    "same_location": (400, "Origin and destination are the same place."),
    "not_found": (404, "Not found."),
    "method_not_allowed": (405, "Method not allowed."),
    "no_route_found": (422, "No truck route was found between these places."),
    "route_too_long": (
        422,
        "This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving.",
    ),
    "rate_limited": (429, "Too many requests. Please wait a moment and try again."),
    "internal_error": (500, "Something went wrong on our side. Please try again."),
    "routing_unavailable": (
        502,
        "The routing service is unavailable right now. Please try again shortly.",
    ),
    "weather_unavailable": (
        502,
        "The weather service is unavailable right now. Please try again shortly.",
    ),
    "geocoding_unavailable": (
        502,
        "Place search is unavailable right now. Please try again shortly.",
    ),
    "routing_rate_limited": (503, "The routing service is busy. Please try again in a minute."),
    "weather_rate_limited": (503, "The weather service is busy. Please try again shortly."),
    "upstream_timeout": (504, "A data provider took too long to answer. Please try again."),
}


# Every HTTP call is mocked, so that no test here can reach a real provider.
pytestmark = pytest.mark.usefixtures("api")


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch):
    """Make the views read a fixed current time."""
    monkeypatch.setattr("planner.views.timezone.now", lambda: NOW)


@pytest.fixture
def plan_service(monkeypatch):
    """Run the real plan service on the fake providers. Returns the (trip, now) it was given."""
    calls = []

    def service(trip, *, now):
        calls.append((trip, now))
        return plan_trip(trip, now=now, fetch_routes=fake_routes, fetch_hourly=fake_weather)

    monkeypatch.setattr("planner.views.plan_trip", service)
    return calls


@pytest.fixture
def stream_service(monkeypatch):
    """Run the two steps of a streamed plan on the fake providers."""
    monkeypatch.setattr(
        "planner.views.find_routes",
        lambda trip, *, now: find_routes(trip, now=now, fetch_routes=fake_routes),
    )
    monkeypatch.setattr(
        "planner.views.finish_plan", lambda found: finish_plan(found, fetch_hourly=fake_weather)
    )


def _iso(value: datetime) -> str:
    return value.isoformat()


def _payload(**changes) -> dict:
    """Return a valid plan request with some fields changed, or removed with ``MISSING``."""
    payload = {
        "origin": dict(CHICAGO),
        "destination": dict(DENVER),
        "depart_at": _iso(NOW + timedelta(hours=2)),
        "load_lb": 42_000,
        "interval_mi": 25,
    }
    payload.update(changes)
    return {name: value for name, value in payload.items() if value is not MISSING}


def _post(path: str, payload):
    return Client().post(path, data=payload, content_type="application/json")


def _post_plan(payload):
    return _post("/api/plan", payload)


def _stream_plan(payload):
    """Ask for a plan as lines of JSON. Returns the response and its parsed lines."""
    response = Client().post(
        "/api/plan",
        data=payload,
        content_type="application/json",
        headers={"Accept": "application/x-ndjson"},
    )
    if not response.streaming:
        return response, []
    chunks = list(response.streaming_content)
    return response, [json.loads(chunk) for chunk in chunks]


def _error(response) -> dict:
    """Return the error of a response, after checking the envelope's exact shape."""
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details", "retry_after_s"}
    return body["error"]


# ---- GET /api/health ----


def test_health_returns_status_and_utc_time():
    response = Client().get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["time"].endswith("Z")


# ---- POST /api/plan: the response ----


def test_plan_response_has_every_key_of_the_contract(plan_service):
    response = _post_plan(_payload())

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert set(body) == {"trip", "sampling", "routes", "recommendation", "heatmap", "warnings"}
    assert set(body["trip"]) == {"origin", "destination", "depart_at", "load_lb", "gross_weight_lb"}
    assert set(body["sampling"]) == {"requested_interval_mi", "interval_mi", "adjusted", "reason"}
    assert set(body["recommendation"]) == {
        "route_id",
        "status",
        "decided_by",
        "headline",
        "reasons",
    }
    assert set(body["heatmap"]) == {"start", "hours", "cell_size_m", "points"}
    assert len(body["routes"]) == 3
    for route in body["routes"]:
        assert set(route) == {
            "id",
            "rank",
            "recommended",
            "distance_mi",
            "duration_s",
            "arrive_at",
            "traffic_delay_s",
            "bbox",
            "summary",
            "segments",
            "checkpoints",
        }
        assert set(route["summary"]) == {
            "miles_by_level",
            "average_risk",
            "worst_level",
            "max_wind_mph",
            "max_gust_mph",
            "max_rain_in_hr",
            "max_snow_in_hr",
        }
        assert set(route["summary"]["miles_by_level"]) == LEVELS
        assert len(route["bbox"]) == 4
        for segment in route["segments"]:
            assert set(segment) == {"level", "from_mi", "to_mi", "coordinates"}
            assert all(len(pair) == 2 for pair in segment["coordinates"])
        for checkpoint in route["checkpoints"]:
            assert set(checkpoint) == {"index", "mile", "lat", "lon", "eta", "weather", "risk"}
            assert set(checkpoint["weather"]) == {
                "wind_mph",
                "gust_mph",
                "effective_wind_mph",
                "rain_in_hr",
                "snow_in_hr",
            }
            assert set(checkpoint["risk"]) == {
                "level",
                "score",
                "wind_level",
                "rain_level",
                "snow_level",
                "load_rule",
            }


def test_plan_response_carries_the_values_of_the_plan(plan_service):
    body = _post_plan(_payload()).json()

    assert body["trip"] == {
        "origin": CHICAGO,
        "destination": DENVER,
        "depart_at": "2026-12-08T22:00:00Z",
        "load_lb": 42_000,
        "gross_weight_lb": 77_000,
    }
    assert body["sampling"] == {
        "requested_interval_mi": 25,
        "interval_mi": 25,
        "adjusted": False,
        "reason": None,
    }
    # Routes stay in route order A, B, C; the rank says which is best.
    assert [(route["id"], route["rank"], route["recommended"]) for route in body["routes"]] == [
        ("A", 2, False),
        ("B", 3, False),
        ("C", 1, True),
    ]
    route_b = body["routes"][1]
    assert route_b["distance_mi"] == 110.0
    assert route_b["duration_s"] == 7_920
    assert route_b["arrive_at"] == "2026-12-09T00:12:00Z"
    assert route_b["traffic_delay_s"] == 60
    assert route_b["bbox"] == [0.0, 0.0, 1.0, 1.0]
    assert route_b["summary"] == {
        "miles_by_level": {
            "low": 85.0,
            "moderate": 0.0,
            "high": 0.0,
            "severe": 25.0,
            "no_travel": 0.0,
        },
        "average_risk": 0.682,
        "worst_level": "severe",
        "max_wind_mph": 40.0,
        "max_gust_mph": 42.0,
        "max_rain_in_hr": 0.0,
        "max_snow_in_hr": 0.0,
    }
    assert [(s["level"], s["from_mi"], s["to_mi"]) for s in route_b["segments"]] == [
        ("low", 0.0, 37.5),
        ("severe", 37.5, 62.5),
        ("low", 62.5, 110.0),
    ]
    checkpoint = route_b["checkpoints"][2]
    assert checkpoint["lat"] == pytest.approx(50 / 110, abs=1e-4)
    assert checkpoint["lon"] == pytest.approx(50 / 110, abs=1e-4)
    assert {name: checkpoint[name] for name in ("index", "mile", "eta", "weather", "risk")} == {
        "index": 2,
        "mile": 50.0,
        "eta": "2026-12-08T23:00:00Z",
        "weather": {
            "wind_mph": 40.0,
            "gust_mph": 42.0,
            "effective_wind_mph": 42.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
        },
        "risk": {
            "level": "severe",
            "score": 3,
            "wind_level": "severe",
            "rain_level": "low",
            "snow_level": "low",
            "load_rule": "L3",
        },
    }
    assert body["recommendation"] == {
        "route_id": "C",
        "status": "ok",
        "decided_by": "duration",
        "headline": "Route C is recommended",
        "reasons": [
            "Severe miles: A 0, B 25, C 0",
            "High miles: A 0, B 0, C 0",
            "Average risk (0–4): A 0.00, B 0.68, C 0.00",
            "Travel time: A 2 h 24 min, B 2 h 12 min, C 2 h 00 min",
        ],
    }
    assert body["heatmap"]["start"] == "2026-12-08T22:00:00Z"
    assert body["heatmap"]["hours"] == 48
    assert 1 <= len(body["heatmap"]["points"]) <= 150
    assert body["warnings"] == []


def test_plan_timestamps_are_utc_with_whole_seconds_and_a_z(plan_service):
    body = _post_plan(_payload(depart_at="2026-12-08T16:00:00.250-06:00")).json()

    stamps = [body["trip"]["depart_at"], body["heatmap"]["start"]]
    for route in body["routes"]:
        stamps.append(route["arrive_at"])
        stamps.extend(checkpoint["eta"] for checkpoint in route["checkpoints"])
    assert all(TIMESTAMP.match(stamp) for stamp in stamps)
    assert body["trip"]["depart_at"] == "2026-12-08T22:00:00Z"


def _awkward_plan() -> TripPlan:
    """Return a plan whose numbers all need rounding, in time zones other than UTC."""
    central = timezone(timedelta(hours=-6))
    depart_at = datetime(2026, 12, 8, 14, 0, 0, 987_654, tzinfo=central)
    trip = TripRequest(
        Place("Chicago, IL", 41.875612345, -87.624449876),
        Place("Denver, CO", 39.73921987, -104.98494321),
        depart_at,
        50_000,
        10,
    )
    checkpoint = Checkpoint(
        index=0,
        mile=24.96,
        lat=41.875612345,
        lon=-87.624449876,
        eta=depart_at + timedelta(seconds=1_799.6),
        weather=WeatherSample(
            wind_mph=12.3449, gust_mph=21.0501, rain_in_hr=0.12345, snow_in_hr=1.23456
        ),
        risk=RiskAssessment(RiskLevel.HIGH, RiskLevel.LOW, RiskLevel.MODERATE, RiskLevel.HIGH),
    )
    segment = Segment(
        RiskLevel.HIGH,
        0.04,
        37.4999,
        ((-87.624449876, 41.875612345), (-104.98494321, 39.73921987)),
    )
    summary = RouteSummary(
        miles_by_level={
            "low": 880.249,
            "moderate": 98.151,
            "high": 25.04,
            "severe": 0.0,
            "no_travel": 0.049,
        },
        average_risk=0.14849,
        worst_level=RiskLevel.HIGH,
        max_wind_mph=22.449,
        max_gust_mph=38.251,
        max_rain_in_hr=0.12345,
        max_snow_in_hr=0.0004,
    )
    route = RoutePlan(
        id="A",
        distance_mi=1_003.449,
        duration_s=54_120.6,
        arrive_at=datetime(2026, 12, 9, 5, 2, 0, 600_000, tzinfo=central),
        traffic_delay_s=419.6,
        bbox=(-104.98494321, 39.73921987, -87.624449876, 41.875612345),
        checkpoints=(checkpoint,),
        segments=(segment,),
        summary=summary,
        rank=1,
        recommended=True,
    )
    return TripPlan(
        trip=trip,
        sampling=Sampling(10, 25, 4_499.6),
        routes=(route,),
        recommendation=Recommendation(
            "A", "caution", "only_route", "Headline", ("Only one route was found.",)
        ),
        heatmap=HeatmapGrid(
            datetime(2026, 12, 8, 14, tzinfo=central),
            48,
            13_824.000000000002,
            ((41.87549, -87.62451), (39.7394, -104.9851)),
        ),
        warnings=("Only 1 distinct route(s) were found for this trip.",),
        timings=PlanTimings(routes_ms=12.4, weather_ms=345.6, compute_ms=78.9),
    )


def test_plan_response_rounds_as_the_contract_says(monkeypatch):
    monkeypatch.setattr("planner.views.plan_trip", lambda trip, *, now: _awkward_plan())

    body = _post_plan(_payload()).json()

    assert body == {
        "trip": {
            # Coordinates: 5 decimals.
            "origin": {"label": "Chicago, IL", "lat": 41.87561, "lon": -87.62445},
            "destination": {"label": "Denver, CO", "lat": 39.73922, "lon": -104.98494},
            "depart_at": "2026-12-08T20:00:00Z",
            "load_lb": 50_000,
            "gross_weight_lb": 80_000,
        },
        "sampling": {
            "requested_interval_mi": 10,
            "interval_mi": 25,
            "adjusted": True,
            "reason": (
                "This trip's route options total 4,500 miles, so weather is sampled every "
                "25 miles instead of 10. The free weather service limits how many points "
                "one trip can use."
            ),
        },
        "routes": [
            {
                "id": "A",
                "rank": 1,
                "recommended": True,
                # Miles: 1 decimal. Durations: whole seconds.
                "distance_mi": 1_003.4,
                "duration_s": 54_121,
                "arrive_at": "2026-12-09T11:02:00Z",
                "traffic_delay_s": 420,
                "bbox": [-104.98494, 39.73922, -87.62445, 41.87561],
                "summary": {
                    "miles_by_level": {
                        "low": 880.2,
                        "moderate": 98.2,
                        "high": 25.0,
                        "severe": 0.0,
                        "no_travel": 0.0,
                    },
                    # Average risk: 3 decimals. Wind: 1. Rain and snow: 3.
                    "average_risk": 0.148,
                    "worst_level": "high",
                    "max_wind_mph": 22.4,
                    "max_gust_mph": 38.3,
                    "max_rain_in_hr": 0.123,
                    "max_snow_in_hr": 0.0,
                },
                "segments": [
                    {
                        "level": "high",
                        "from_mi": 0.0,
                        "to_mi": 37.5,
                        "coordinates": [[-87.62445, 41.87561], [-104.98494, 39.73922]],
                    }
                ],
                "checkpoints": [
                    {
                        "index": 0,
                        "mile": 25.0,
                        "lat": 41.87561,
                        "lon": -87.62445,
                        "eta": "2026-12-08T20:30:00Z",
                        "weather": {
                            "wind_mph": 12.3,
                            "gust_mph": 21.1,
                            "effective_wind_mph": 21.1,
                            "rain_in_hr": 0.123,
                            "snow_in_hr": 1.235,
                        },
                        "risk": {
                            "level": "high",
                            "score": 2,
                            "wind_level": "low",
                            "rain_level": "moderate",
                            "snow_level": "high",
                            "load_rule": None,
                        },
                    }
                ],
            }
        ],
        "recommendation": {
            "route_id": "A",
            "status": "caution",
            "decided_by": "only_route",
            "headline": "Headline",
            "reasons": ["Only one route was found."],
        },
        # Heatmap points: 3 decimals. Cell size: whole metres.
        "heatmap": {
            "start": "2026-12-08T20:00:00Z",
            "hours": 48,
            "cell_size_m": 13_824,
            "points": [[41.875, -87.625], [39.739, -104.985]],
        },
        "warnings": ["Only 1 distinct route(s) were found for this trip."],
    }
    route = body["routes"][0]
    assert isinstance(route["duration_s"], int)
    assert isinstance(route["traffic_delay_s"], int)
    assert isinstance(body["heatmap"]["cell_size_m"], int)


@pytest.mark.parametrize(
    ("load_lb", "gross_weight_lb"),
    [(0, 35_000), (42_000, 77_000), (45_000, 80_000), (80_000, 80_000)],
)
def test_gross_weight_is_the_load_plus_the_truck_capped_at_80000_lb(
    plan_service, load_lb, gross_weight_lb
):
    body = _post_plan(_payload(load_lb=load_lb)).json()

    assert body["trip"]["load_lb"] == load_lb
    assert body["trip"]["gross_weight_lb"] == gross_weight_lb


def test_server_timing_header_reports_routes_weather_and_compute(monkeypatch):
    monkeypatch.setattr("planner.views.plan_trip", lambda trip, *, now: _awkward_plan())

    response = _post_plan(_payload())

    assert response["Server-Timing"] == "routes;dur=12, weather;dur=346, compute;dur=79"


def test_server_timing_header_is_measured_for_a_real_plan(plan_service):
    response = _post_plan(_payload())

    assert re.fullmatch(
        r"routes;dur=\d+, weather;dur=\d+, compute;dur=\d+", response["Server-Timing"]
    )


# ---- POST /api/plan: validation ----


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        pytest.param({"origin": MISSING}, "origin", id="missing origin"),
        pytest.param({"destination": MISSING}, "destination", id="missing destination"),
        pytest.param({"origin": "Chicago, IL"}, "origin", id="origin is not an object"),
        pytest.param({"origin": {**CHICAGO, "lat": 91}}, "origin.lat", id="latitude 91"),
        pytest.param(
            {"destination": {**DENVER, "lat": -90.5}}, "destination.lat", id="latitude -90.5"
        ),
        pytest.param({"origin": {**CHICAGO, "lon": 181}}, "origin.lon", id="longitude 181"),
        pytest.param({"origin": {**CHICAGO, "lat": "41.8"}}, "origin.lat", id="latitude as text"),
        pytest.param({"origin": {**CHICAGO, "lat": True}}, "origin.lat", id="latitude true"),
        pytest.param(
            {"origin": {"label": "Chicago, IL", "lon": -87.6244}}, "origin.lat", id="no latitude"
        ),
        pytest.param({"origin": {**CHICAGO, "label": ""}}, "origin.label", id="empty label"),
        pytest.param({"origin": {**CHICAGO, "label": "   "}}, "origin.label", id="blank label"),
        pytest.param(
            {"destination": {**DENVER, "label": "x" * 201}},
            "destination.label",
            id="label of 201 characters",
        ),
        pytest.param({"origin": {**CHICAGO, "label": 7}}, "origin.label", id="label is a number"),
        pytest.param({"interval_mi": 15}, "interval_mi", id="interval 15"),
        pytest.param({"interval_mi": 25.0}, "interval_mi", id="interval 25.0"),
        pytest.param({"interval_mi": "25"}, "interval_mi", id="interval as text"),
        pytest.param({"interval_mi": MISSING}, "interval_mi", id="missing interval"),
        pytest.param({"load_lb": -1}, "load_lb", id="load -1"),
        pytest.param({"load_lb": 80_001}, "load_lb", id="load 80,001"),
        pytest.param({"load_lb": 1.5}, "load_lb", id="load 1.5"),
        pytest.param({"load_lb": "42000"}, "load_lb", id="load as text"),
        pytest.param({"load_lb": True}, "load_lb", id="load true"),
        pytest.param({"load_lb": MISSING}, "load_lb", id="missing load"),
        pytest.param(
            {"depart_at": _iso(NOW + timedelta(days=11))}, "depart_at", id="11 days ahead"
        ),
        pytest.param({"depart_at": _iso(NOW - timedelta(hours=2))}, "depart_at", id="2 hours ago"),
        pytest.param({"depart_at": "2026-12-08T22:00:00"}, "depart_at", id="no UTC offset"),
        pytest.param({"depart_at": "tomorrow at noon"}, "depart_at", id="not a date"),
        pytest.param({"depart_at": 1_796_767_200}, "depart_at", id="departure as a number"),
        pytest.param({"depart_at": MISSING}, "depart_at", id="missing departure"),
    ],
)
def test_invalid_plan_input_is_a_400_that_names_the_field(plan_service, changes, field):
    response = _post_plan(_payload(**changes))

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "invalid_request"
    assert error["message"] == "Please check the highlighted fields."
    assert error["retry_after_s"] is None
    assert list(error["details"]) == [field]
    assert isinstance(error["details"][field], str) and error["details"][field]
    # Nothing was planned, so no provider was asked for anything.
    assert plan_service == []


def test_every_bad_part_of_a_place_is_named(plan_service):
    response = _post_plan(_payload(origin={"label": "", "lat": 91, "lon": -181}))

    assert response.status_code == 400
    assert set(_error(response)["details"]) == {"origin.label", "origin.lat", "origin.lon"}


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("{not json", id="broken JSON"),
        pytest.param("[1, 2, 3]", id="a list"),
        pytest.param('"plan"', id="a string"),
        pytest.param(b"\xff\xfe", id="not text"),
    ],
)
def test_a_body_that_is_not_a_json_object_is_a_400(plan_service, body):
    response = Client().post("/api/plan", data=body, content_type="application/json")

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "invalid_request"
    assert list(error["details"]) == ["request"]
    assert plan_service == []


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"origin": {**CHICAGO, "lat": 90, "lon": -180}}, id="latitude 90"),
        pytest.param({"destination": {**DENVER, "lat": -90, "lon": 180}}, id="latitude -90"),
        pytest.param({"origin": {**CHICAGO, "label": "x" * 200}}, id="label of 200 characters"),
        pytest.param({"load_lb": 0}, id="load 0"),
        pytest.param({"load_lb": 80_000}, id="load 80,000"),
        pytest.param({"interval_mi": 10}, id="interval 10"),
        pytest.param({"interval_mi": 50}, id="interval 50"),
        pytest.param({"depart_at": "2026-12-08T22:00:00Z"}, id="departure with Z"),
        pytest.param({"depart_at": "2026-12-08T16:00:00-06:00"}, id="departure with an offset"),
    ],
)
def test_values_on_the_limits_are_accepted(plan_service, changes):
    response = _post_plan(_payload(**changes))

    assert response.status_code == 200
    assert len(plan_service) == 1


def test_validated_trip_is_what_the_service_receives(plan_service):
    _post_plan(_payload(origin={**CHICAGO, "label": "  Chicago, IL "}, interval_mi=10))

    ((trip, now),) = plan_service
    assert now == NOW
    assert trip == TripRequest(
        Place("Chicago, IL", 41.8756, -87.6244),
        Place("Denver, CO", 39.7392, -104.9849),
        NOW + timedelta(hours=2),
        42_000,
        10,
    )


# ---- same location ----


def test_places_half_a_mile_apart_are_the_same_location(plan_service):
    # 0.5 miles north of the origin: 0.5 / 69.09 degrees of latitude.
    nearby = {"label": "Down the road", "lat": 41.8756 + 0.5 / 69.09, "lon": -87.6244}

    response = _post_plan(_payload(destination=nearby))

    assert response.status_code == 400
    assert _error(response) == {
        "code": "same_location",
        "message": "Origin and destination are the same place.",
        "details": {},
        "retry_after_s": None,
    }
    assert plan_service == []


def test_identical_places_are_the_same_location(plan_service):
    response = _post_plan(_payload(destination=dict(CHICAGO)))

    assert response.status_code == 400
    assert _error(response)["code"] == "same_location"


def test_places_a_mile_and_a_half_apart_are_planned(plan_service):
    nearby = {"label": "Next town", "lat": 41.8756 + 1.5 / 69.09, "lon": -87.6244}

    response = _post_plan(_payload(destination=nearby))

    assert response.status_code == 200


# ---- departure time ----


def test_a_departure_10_minutes_ago_is_planned_from_now_with_a_warning(plan_service):
    response = _post_plan(_payload(depart_at=_iso(NOW - timedelta(minutes=10))))

    assert response.status_code == 200
    body = response.json()
    assert body["trip"]["depart_at"] == "2026-12-08T20:00:00Z"
    assert body["warnings"] == [DEPARTURE_WARNING]
    assert body["routes"][0]["checkpoints"][0]["eta"] == "2026-12-08T20:00:00Z"
    ((trip, now),) = plan_service
    assert trip.depart_at == NOW
    assert now == NOW


def test_a_passed_departure_is_replaced_by_now_without_microseconds(monkeypatch, plan_service):
    monkeypatch.setattr("planner.views.timezone.now", lambda: NOW.replace(microsecond=654_321))

    response = _post_plan(_payload(depart_at=_iso(NOW - timedelta(minutes=10))))

    assert response.status_code == 200
    assert plan_service[0][0].depart_at == NOW


@pytest.mark.parametrize(
    ("offset", "status", "warned"),
    [
        pytest.param(timedelta(minutes=-61), 400, False, id="61 minutes ago"),
        pytest.param(timedelta(minutes=-60, seconds=-1), 400, False, id="60 min 1 s ago"),
        pytest.param(timedelta(minutes=-60), 200, True, id="60 minutes ago"),
        pytest.param(timedelta(seconds=-1), 200, True, id="1 second ago"),
        pytest.param(timedelta(0), 200, False, id="now"),
        pytest.param(timedelta(minutes=1), 200, False, id="in 1 minute"),
        pytest.param(timedelta(days=10), 200, False, id="in exactly 10 days"),
        pytest.param(timedelta(days=10, minutes=1), 400, False, id="in 10 days 1 minute"),
    ],
)
def test_departure_window(plan_service, offset, status, warned):
    response = _post_plan(_payload(depart_at=_iso(NOW + offset)))

    assert response.status_code == status
    if status == 200:
        assert (DEPARTURE_WARNING in response.json()["warnings"]) is warned
    else:
        assert list(_error(response)["details"]) == ["depart_at"]


def test_departure_warning_comes_before_the_route_count_warning(monkeypatch):
    def two_routes(*args, **kwargs):
        return fake_routes(*args, **kwargs)[:2]

    monkeypatch.setattr(
        "planner.views.plan_trip",
        lambda trip, *, now: plan_trip(
            trip, now=now, fetch_routes=two_routes, fetch_hourly=fake_weather
        ),
    )

    body = _post_plan(_payload(depart_at=_iso(NOW - timedelta(minutes=10)))).json()

    assert body["warnings"] == [
        DEPARTURE_WARNING,
        "Only 2 distinct route(s) were found for this trip.",
    ]
    assert len(body["routes"]) == 2


def test_adjusted_sampling_is_reported_in_sampling_and_not_as_a_warning(monkeypatch):
    plan = _awkward_plan()
    monkeypatch.setattr("planner.views.plan_trip", lambda trip, *, now: plan)

    body = _post_plan(_payload(interval_mi=10)).json()

    assert body["sampling"]["adjusted"] is True
    assert body["sampling"]["reason"].startswith("This trip's route options total 4,500 miles")
    assert all("sampled every" not in warning for warning in body["warnings"])


# ---- errors ----


def test_the_error_table_covers_every_code():
    assert set(ERRORS) == set(errors.ERRORS)


@pytest.mark.parametrize("code", sorted(errors.ERRORS))
def test_error_code_has_its_status_and_message(monkeypatch, code):
    status, message = ERRORS[code]
    # Any exception that is not a PlannerError is a bug on our side.
    failure = RuntimeError("boom") if code == "internal_error" else PlannerError(code)
    monkeypatch.setattr("planner.views.plan_trip", raising(failure))

    response = _post_plan(_payload())

    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    assert _error(response) == {
        "code": code,
        "message": message,
        "details": {},
        "retry_after_s": None,
    }


@pytest.mark.parametrize(
    ("code", "seconds"), [("routing_rate_limited", 60), ("weather_rate_limited", 40)]
)
def test_retry_after_is_passed_on_to_the_client(monkeypatch, code, seconds):
    monkeypatch.setattr(
        "planner.views.plan_trip", raising(PlannerError(code, retry_after_s=seconds))
    )

    response = _post_plan(_payload())

    assert response.status_code == 503
    assert _error(response)["retry_after_s"] == seconds


def test_an_unexpected_exception_is_logged_and_tells_the_client_nothing(monkeypatch, caplog):
    monkeypatch.setattr(
        "planner.views.plan_trip", raising(RuntimeError("database password is hunter2"))
    )

    with caplog.at_level(logging.ERROR):
        response = _post_plan(_payload())

    assert response.status_code == 500
    assert "hunter2" not in response.content.decode()
    assert _error(response)["code"] == "internal_error"
    # The server log keeps the traceback.
    record = next(r for r in caplog.records if "Unhandled error in PlanView" in r.getMessage())
    assert record.exc_info is not None
    assert "hunter2" in caplog.text


def test_a_planner_error_is_not_logged_as_a_bug(monkeypatch, caplog):
    monkeypatch.setattr("planner.views.plan_trip", raising(PlannerError("no_route_found")))

    with caplog.at_level(logging.ERROR):
        _post_plan(_payload())

    assert not [r for r in caplog.records if "Unhandled error" in r.getMessage()]


@pytest.mark.parametrize(
    ("code", "status"),
    [("routing_unavailable", 502), ("weather_rate_limited", 503), ("upstream_timeout", 504)],
)
def test_a_provider_failure_is_logged_as_one_warning_that_names_its_code(
    monkeypatch, caplog, code, status
):
    monkeypatch.setattr("planner.views.plan_trip", raising(PlannerError(code)))

    with caplog.at_level(logging.DEBUG, logger="planner.views"):
        response = _post_plan(_payload())

    assert response.status_code == status
    (record,) = [r for r in caplog.records if r.name == "planner.views"]
    assert record.levelno == logging.WARNING
    assert record.getMessage() == f"PlanView answered HTTP {status} ({code})"
    # The line names the code and nothing else of the error.
    assert record.exc_info is None
    assert PlannerError(code).message not in caplog.text


@pytest.mark.parametrize("code", ["invalid_request", "no_route_found", "route_too_long"])
def test_an_error_that_is_the_requests_own_is_not_logged(monkeypatch, caplog, code):
    monkeypatch.setattr("planner.views.plan_trip", raising(PlannerError(code)))

    with caplog.at_level(logging.DEBUG, logger="planner.views"):
        response = _post_plan(_payload())

    assert response.status_code < 500
    assert [r for r in caplog.records if r.name == "planner.views"] == []


# ---- unknown paths and methods ----


@pytest.mark.parametrize(
    "path", ["/api/unknown", "/api/plan/", "/api/health/", "/api", "/", "/favicon.ico"]
)
def test_an_unknown_path_is_not_found_in_the_error_format(path):
    response = Client().get(path)

    assert response.status_code == 404
    assert _error(response) == {
        "code": "not_found",
        "message": "Not found.",
        "details": {},
        "retry_after_s": None,
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("put", "/api/plan"),
        ("delete", "/api/plan"),
        ("get", "/api/plan"),
        ("patch", "/api/plan"),
        ("get", "/api/heatmap"),
        ("post", "/api/geocode/suggest"),
        ("post", "/api/health"),
    ],
)
def test_an_unsupported_method_is_method_not_allowed_in_the_error_format(method, path):
    response = getattr(Client(), method)(path, data={}, content_type="application/json")

    assert response.status_code == 405
    assert _error(response) == {
        "code": "method_not_allowed",
        "message": "Method not allowed.",
        "details": {},
        "retry_after_s": None,
    }


# ---- JSON whatever the client asks for ----


def test_a_format_parameter_is_ignored_and_the_answer_is_json():
    response = Client().get("/api/health", {"format": "xml"})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response.json()["status"] == "ok"


def test_an_accept_header_that_excludes_json_still_gets_json():
    response = Client().get("/api/health", headers={"accept": "text/html"})

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    assert response.json()["status"] == "ok"


# ---- GET /api/geocode/suggest ----


@pytest.fixture
def suggest_service(monkeypatch):
    """Answer every place search with Chicago. Returns the queries it was given."""
    queries = []

    def suggest(query):
        queries.append(query)
        return "photon", [Place("Chicago, Illinois, United States", 41.875562345, -87.624421)]

    monkeypatch.setattr("planner.views.geocode.suggest", suggest)
    return queries


def test_suggest_returns_the_query_the_source_and_rounded_places(suggest_service):
    response = Client().get("/api/geocode/suggest", {"q": "  chic "})

    assert response.status_code == 200
    assert response.json() == {
        "query": "chic",
        "source": "photon",
        "results": [
            {"label": "Chicago, Illinois, United States", "lat": 41.87556, "lon": -87.62442}
        ],
    }
    assert suggest_service == ["chic"]


def test_a_suggest_answer_with_places_may_be_kept_by_browsers_and_the_hosts_cache(
    suggest_service,
):
    response = Client().get("/api/geocode/suggest", {"q": "chic"})

    assert response["Cache-Control"] == "public, max-age=3600, s-maxage=86400"


def test_suggest_without_matches_is_a_200_with_an_empty_list_that_nobody_keeps(monkeypatch):
    monkeypatch.setattr("planner.views.geocode.suggest", lambda query: ("tomtom", []))

    response = Client().get("/api/geocode/suggest", {"q": "zzzzzz"})

    assert response.status_code == 200
    assert response.json() == {"query": "zzzzzz", "source": "tomtom", "results": []}
    # An empty answer may only mean that a provider was down for a moment.
    assert "Cache-Control" not in response


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({"q": "ab"}, id="2 characters"),
        pytest.param({"q": "  ab   "}, id="2 characters and spaces"),
        pytest.param({"q": ""}, id="empty"),
        pytest.param({}, id="missing"),
        pytest.param({"q": "x" * 121}, id="121 characters"),
    ],
)
def test_suggest_with_a_query_outside_3_to_120_characters_is_a_400(suggest_service, params):
    response = Client().get("/api/geocode/suggest", params)

    assert response.status_code == 400
    error = _error(response)
    assert error["code"] == "invalid_request"
    assert list(error["details"]) == ["q"]
    assert suggest_service == []


@pytest.mark.parametrize("query", ["abc", "x" * 120])
def test_suggest_accepts_3_to_120_characters(suggest_service, query):
    response = Client().get("/api/geocode/suggest", {"q": query})

    assert response.status_code == 200
    assert suggest_service == [query]


def test_suggest_answers_502_that_nobody_keeps_when_both_providers_failed(monkeypatch):
    monkeypatch.setattr(
        "planner.views.geocode.suggest", raising(PlannerError("geocoding_unavailable"))
    )

    response = Client().get("/api/geocode/suggest", {"q": "chic"})

    assert response.status_code == 502
    assert _error(response)["code"] == "geocoding_unavailable"
    assert "Cache-Control" not in response


# ---- POST /api/plan as a stream ----


def test_a_streamed_plan_is_the_routes_and_then_the_same_plan(stream_service, plan_service):
    response, lines = _stream_plan(_payload())
    whole = _post_plan(_payload()).json()

    assert response.status_code == 200
    assert response["Content-Type"] == "application/x-ndjson"
    assert [line["event"] for line in lines] == ["routes", "plan"]
    assert lines[1]["plan"] == whole
    assert re.fullmatch(r"routes;dur=\d+, weather;dur=\d+, compute;dur=\d+", lines[1]["timing"])


def test_each_streamed_line_is_sent_as_it_is_ready(stream_service):
    response = Client().post(
        "/api/plan",
        data=_payload(),
        content_type="application/json",
        headers={"Accept": "application/x-ndjson"},
    )

    chunks = list(response.streaming_content)

    # One chunk per line, each ending in a newline: the routes can reach the
    # page while the weather is still being read.
    assert len(chunks) == 2
    assert all(chunk.endswith(b"\n") and chunk.count(b"\n") == 1 for chunk in chunks)


def test_a_compressed_stream_still_hands_over_the_routes_before_the_plan(stream_service):
    response = Client().post(
        "/api/plan",
        data=_payload(),
        content_type="application/json",
        headers={"Accept": "application/x-ndjson", "Accept-Encoding": "gzip, br"},
    )

    assert response["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in response["Vary"]
    chunks = list(response.streaming_content)
    reader = zlib.decompressobj(wbits=zlib.MAX_WBITS | 16)
    # The first chunk alone unpacks to the whole first line: nothing of it is
    # held back to be sent with the plan.
    first = json.loads(reader.decompress(chunks[0]))
    assert first["event"] == "routes"
    rest = b"".join(reader.decompress(chunk) for chunk in chunks[1:])
    assert json.loads(rest)["event"] == "plan"


def test_the_streamed_routes_have_what_the_page_draws(stream_service):
    _, lines = _stream_plan(_payload())

    found = lines[0]
    assert set(found) == {"event", "routes", "checkpoints", "forecast_start"}
    assert found["checkpoints"] == 6 + 6 + 5
    assert [route["id"] for route in found["routes"]] == ["A", "B", "C"]
    for route in found["routes"]:
        assert set(route) == {"id", "distance_mi", "duration_s", "bbox", "coordinates"}
        assert len(route["bbox"]) == 4
        # [longitude, latitude], from the origin (0, 0) to the destination (1, 1).
        assert route["coordinates"][0] == [0.0, 0.0]
        assert route["coordinates"][-1] == [1.0, 1.0]
    assert [route["distance_mi"] for route in found["routes"]] == [120.0, 110.0, 100.0]


def test_the_streamed_routes_name_the_hour_the_plans_heatmap_will_start_at(stream_service):
    _, lines = _stream_plan(_payload(depart_at=_iso(NOW + timedelta(hours=2, minutes=40))))

    assert lines[0]["forecast_start"] == "2026-12-08T22:00:00Z"
    assert lines[0]["forecast_start"] == lines[1]["plan"]["heatmap"]["start"]


def test_a_streamed_plan_carries_the_warnings_of_its_request(stream_service):
    _, lines = _stream_plan(_payload(depart_at=_iso(NOW - timedelta(minutes=10))))

    assert lines[1]["plan"]["warnings"] == [DEPARTURE_WARNING]


def test_a_streamed_plan_with_bad_input_is_an_ordinary_400(stream_service):
    response, lines = _stream_plan(_payload(load_lb=-1))

    assert response.status_code == 400
    assert lines == []
    assert _error(response)["details"] == {
        "load_lb": "Load weight must be a whole number from 0 to 80,000 lb."
    }


def test_a_routing_failure_of_a_streamed_plan_is_an_ordinary_error(monkeypatch):
    monkeypatch.setattr(
        "planner.views.find_routes",
        raising(PlannerError("routing_rate_limited", retry_after_s=60)),
    )

    response, lines = _stream_plan(_payload())

    assert response.status_code == 503
    assert lines == []
    assert _error(response)["retry_after_s"] == 60


def test_a_weather_failure_of_a_streamed_plan_is_its_last_line(monkeypatch, stream_service, caplog):
    monkeypatch.setattr(
        "planner.views.finish_plan",
        raising(PlannerError("weather_rate_limited", retry_after_s=42)),
    )

    with caplog.at_level(logging.WARNING):
        response, lines = _stream_plan(_payload())

    assert "A streamed plan ended with HTTP 503 (weather_rate_limited)" in caplog.text

    # The routes had gone out with a 200 before the weather was asked for.
    assert response.status_code == 200
    assert [line["event"] for line in lines] == ["routes", "error"]
    assert lines[1]["error"] == {
        "code": "weather_rate_limited",
        "message": "The weather service is busy. Please try again shortly.",
        "details": {},
        "retry_after_s": 42,
    }


def test_a_bug_while_streaming_is_an_internal_error_line_and_is_logged(
    monkeypatch, stream_service, caplog
):
    monkeypatch.setattr("planner.views.finish_plan", raising(RuntimeError("secret detail")))

    with caplog.at_level(logging.ERROR):
        _, lines = _stream_plan(_payload())

    assert lines[1]["error"]["code"] == "internal_error"
    assert "secret detail" not in json.dumps(lines)
    assert "Unhandled error while streaming a plan" in caplog.text


def test_a_plan_is_one_json_document_unless_a_stream_is_asked_for(stream_service, plan_service):
    response = Client().post(
        "/api/plan",
        data=_payload(),
        content_type="application/json",
        headers={"Accept": "application/json, text/plain, */*"},
    )

    assert not response.streaming
    assert response["Content-Type"] == "application/json"


# ---- POST /api/plan/prepare ----


@pytest.fixture
def prepare_service(monkeypatch):
    """Record the trips whose routes were asked for ahead of a plan."""
    calls = []
    monkeypatch.setattr(
        "planner.views.prepare_routes", lambda trip, *, now: calls.append((trip, now))
    )
    return calls


def test_prepare_takes_a_plan_request_and_answers_with_no_content(prepare_service):
    response = _post("/api/plan/prepare", _payload())

    assert response.status_code == 204
    assert response.content == b""
    [(trip, now)] = prepare_service
    assert (trip.origin.label, trip.destination.label) == ("Chicago, IL", "Denver, CO")
    assert trip.depart_at == NOW + timedelta(hours=2)
    assert trip.load_lb == 42_000
    assert now == NOW


def test_prepare_refuses_what_a_plan_would_refuse(prepare_service):
    response = _post("/api/plan/prepare", _payload(origin=MISSING))

    assert response.status_code == 400
    assert _error(response)["code"] == "invalid_request"
    assert prepare_service == []


def test_prepare_reports_a_routing_failure_in_the_error_envelope(monkeypatch):
    monkeypatch.setattr("planner.views.prepare_routes", raising(PlannerError("no_route_found")))

    response = _post("/api/plan/prepare", _payload())

    assert response.status_code == 422
    assert _error(response)["code"] == "no_route_found"


def test_prepare_only_accepts_post(prepare_service):
    response = Client().get("/api/plan/prepare")

    assert response.status_code == 405
    assert _error(response)["code"] == "method_not_allowed"


def test_a_plan_after_prepare_does_not_ask_the_routing_service_again(api, api_key, monkeypatch):
    asked = []

    def routing(request):
        asked.append(request.url.split("?")[0])
        return 200, {}, json.dumps(load_fixture("tomtom_three_routes.json"))

    api.add_callback("GET", re.compile(r"https://api\.tomtom\.com/routing/.*"), callback=routing)
    monkeypatch.setattr(
        "planner.views.plan_trip",
        lambda trip, *, now: plan_trip(trip, now=now, fetch_hourly=fake_weather),
    )

    assert _post("/api/plan/prepare", _payload()).status_code == 204
    asked_by_prepare = len(asked)
    plan = _post_plan(_payload(depart_at=_iso(NOW + timedelta(hours=2, minutes=20))))

    assert plan.status_code == 200
    assert asked_by_prepare >= 1
    # The plan, for a departure in the same hour, started from the kept routes.
    assert len(asked) == asked_by_prepare


# ---- throttling ----


def test_prepare_has_its_own_limit_and_leaves_the_plan_limit_alone(
    monkeypatch, prepare_service, plan_service
):
    monkeypatch.setattr(PrepareThrottle, "rate", "1/min", raising=False)

    assert _post("/api/plan/prepare", _payload()).status_code == 204
    throttled = _post("/api/plan/prepare", _payload())

    assert throttled.status_code == 429
    assert _error(throttled)["code"] == "rate_limited"
    assert _post_plan(_payload()).status_code == 200


def test_the_third_plan_request_is_rate_limited_at_2_a_minute(monkeypatch, plan_service):
    monkeypatch.setattr(PlanThrottle, "rate", "2/min", raising=False)

    first, second, third = (_post_plan(_payload()) for _ in range(3))

    assert (first.status_code, second.status_code) == (200, 200)
    assert third.status_code == 429
    error = _error(third)
    assert error["code"] == "rate_limited"
    assert error["message"] == "Too many requests. Please wait a moment and try again."
    assert error["details"] == {}
    assert isinstance(error["retry_after_s"], int)
    assert 1 <= error["retry_after_s"] <= 60
    # The throttled request never reached the service.
    assert len(plan_service) == 2


def test_each_endpoint_has_its_own_limit(monkeypatch, plan_service, suggest_service):
    monkeypatch.setattr(PlanThrottle, "rate", "1/min", raising=False)
    assert _post_plan(_payload()).status_code == 200
    assert _post_plan(_payload()).status_code == 429

    assert Client().get("/api/geocode/suggest", {"q": "chic"}).status_code == 200
    assert Client().get("/api/health").status_code == 200
