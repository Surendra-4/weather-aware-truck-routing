"""Heatmap service and endpoint: 49 hourly severities per grid point (PLAN.md M4.3)."""

from datetime import UTC, datetime, timedelta

import pytest
import responses
from django.test import Client

from planner.clients import open_meteo
from planner.domain.constants import HEATMAP_MAX_CELLS
from planner.domain.models import HourlySeries, weather_key
from planner.errors import PlannerError
from planner.services.heatmap import heatmap

START = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
POINTS = [(41.875, -87.624), (40.5, -95.0)]


def steady_weather(wind=12.0, gust=None, rain=0.0, snow=0.0):
    """Return a weather source with the same values at every point and hour."""

    def fetch(points, start, end):
        hours = int((end - start).total_seconds() // 3600) + 1
        times = tuple(start + timedelta(hours=hour) for hour in range(hours))
        series = HourlySeries(
            times=times,
            wind_mph=(wind,) * hours,
            gust_mph=(gust,) * hours,
            rain_in_hr=(rain,) * hours,
            snow_in_hr=(snow,) * hours,
        )
        return {weather_key(point): series for point in points}

    return fetch


def hourly_weather(points, start, end):
    """Return wind that equals the hour index, so every hour can be told apart."""
    hours = int((end - start).total_seconds() // 3600) + 1
    times = tuple(start + timedelta(hours=hour) for hour in range(hours))
    wind = tuple(float(hour) for hour in range(hours))
    series = HourlySeries(times, wind, wind, (0.0,) * hours, (0.0,) * hours)
    return {weather_key(point): series for point in points}


# ---- service ----


def test_there_are_49_timestamps_one_hour_apart_starting_at_start():
    result = heatmap(START, POINTS, 0, fetch_hourly=steady_weather())

    assert result.start == START
    assert result.hours == 48
    assert len(result.times) == 49
    assert result.times[0] == START
    assert all(
        later - earlier == timedelta(hours=1)
        for earlier, later in zip(result.times, result.times[1:], strict=False)
    )


def test_there_is_one_row_of_49_values_per_point_all_from_0_to_1():
    result = heatmap(START, POINTS, 0, fetch_hourly=steady_weather(wind=70.0, rain=2.0))

    assert len(result.severity) == len(POINTS)
    assert all(len(row) == 49 for row in result.severity)
    assert all(0 <= value <= 1 for row in result.severity for value in row)


def test_each_value_is_the_severity_of_that_hours_weather():
    result = heatmap(START, POINTS[:1], 0, fetch_hourly=hourly_weather)

    row = result.severity[0]
    # Wind equals the hour index: 0 mph is 0, 25 mph is the Moderate bound (0.25),
    # 35 mph is the High bound (0.5) and 45 mph the Severe bound (0.75).
    assert row[0] == 0
    assert row[25] == 0.25
    assert row[35] == 0.5
    assert row[45] == 0.75
    assert list(row) == sorted(row)


def test_the_weather_is_asked_for_the_grid_points_over_the_48_hours():
    asked = {}

    def fetch(points, start, end):
        asked.update(points=points, start=start, end=end)
        return steady_weather()(points, start, end)

    heatmap(START, POINTS, 0, fetch_hourly=fetch)

    assert asked == {"points": POINTS, "start": START, "end": START + timedelta(hours=48)}


def test_a_heavier_load_gives_a_higher_value_in_the_same_40_mph_wind():
    weather = steady_weather(wind=40.0)

    empty = heatmap(START, POINTS[:1], 0, fetch_hourly=weather).severity[0][0]
    loaded = heatmap(START, POINTS[:1], 45_000, fetch_hourly=weather).severity[0][0]

    assert empty == 0.62  # (2 + 5/10) / 4, rounded
    assert loaded == 0.88  # one level higher under the 40,000 lb load rule
    assert loaded > empty


@pytest.mark.parametrize(
    ("wind", "gust", "expected"),
    [
        pytest.param(None, 30.0, 0.38, id="missing wind uses the gust"),
        pytest.param(30.0, None, 0.38, id="missing gust uses the wind"),
        pytest.param(None, None, 0.0, id="no wind value at all counts as calm"),
    ],
)
def test_a_missing_wind_value_never_fails_the_heatmap(wind, gust, expected):
    result = heatmap(START, POINTS[:1], 0, fetch_hourly=steady_weather(wind=wind, gust=gust))

    assert set(result.severity[0]) == {expected}


def test_missing_rain_and_snow_count_as_zero():
    result = heatmap(START, POINTS[:1], 0, fetch_hourly=steady_weather(rain=None, snow=None))

    assert set(result.severity[0]) == {0.12}  # the 12 mph wind alone


def test_a_point_without_a_forecast_is_weather_unavailable():
    def fetch(points, start, end):
        answer = steady_weather()(points, start, end)
        del answer[(40.5, -95.0)]
        return answer

    with pytest.raises(PlannerError) as raised:
        heatmap(START, POINTS, 0, fetch_hourly=fetch)

    assert raised.value.code == "weather_unavailable"


def test_a_forecast_that_stops_early_is_weather_unavailable():
    def fetch(points, start, end):
        return steady_weather()(points, start, end - timedelta(hours=5))

    with pytest.raises(PlannerError) as raised:
        heatmap(START, POINTS, 0, fetch_hourly=fetch)

    assert raised.value.code == "weather_unavailable"


@responses.activate
def test_a_second_identical_call_makes_no_http_request(monkeypatch):
    # No relay address: the client asks Open-Meteo itself.
    monkeypatch.delenv("OPEN_METEO_BASE_URL", raising=False)
    hours = [int((START + timedelta(hours=hour)).timestamp()) for hour in range(49)]
    point = {
        "hourly": {
            "time": hours,
            "wind_speed_10m": [12.0] * 49,
            "wind_gusts_10m": [20.0] * 49,
            "rain": [0.0] * 49,
            "showers": [0.0] * 49,
            "snowfall": [0.0] * 49,
        }
    }
    responses.post("https://api.open-meteo.com/v1/forecast", json=[point, point])

    first = heatmap(START, POINTS, 0, fetch_hourly=open_meteo.fetch_hourly)
    second = heatmap(START, POINTS, 0, fetch_hourly=open_meteo.fetch_hourly)

    assert len(responses.calls) == 1
    assert first.severity == second.severity


# ---- endpoint ----

NOW = datetime(2026, 12, 8, 20, 30, tzinfo=UTC)


@pytest.fixture
def api(monkeypatch):
    """Fix the clock and answer the weather from a fake. Returns a function that posts a body."""
    monkeypatch.setattr("planner.views.timezone.now", lambda: NOW)
    monkeypatch.setattr(
        "planner.views.heatmap",
        lambda start, points, load_lb: heatmap(
            start, points, load_lb, fetch_hourly=steady_weather(wind=40.0)
        ),
    )

    def post(body):
        return Client().post("/api/heatmap", data=body, content_type="application/json")

    return post


def body(**changes):
    value = {
        "start": "2026-12-08T20:00:00Z",
        "hours": 48,
        "load_lb": 42_000,
        "points": [list(point) for point in POINTS],
    }
    value.update(changes)
    return value


def test_the_endpoint_returns_start_hours_times_and_severity(api):
    response = api(body())

    assert response.status_code == 200
    data = response.json()
    assert set(data) == {"start", "hours", "times", "severity"}
    assert data["start"] == "2026-12-08T20:00:00Z"
    assert data["hours"] == 48
    assert len(data["times"]) == 49
    assert data["times"][0] == "2026-12-08T20:00:00Z"
    assert data["times"][-1] == "2026-12-10T20:00:00Z"
    assert len(data["severity"]) == 2
    # 40 mph with 42,000 lb is one level higher under the load rule.
    assert data["severity"][0] == [0.88] * 49


def test_the_load_weight_reaches_the_severity(api):
    assert api(body(load_lb=0)).json()["severity"][0][0] == 0.62


def test_a_start_with_another_utc_offset_is_read_as_the_same_hour(api):
    response = api(body(start="2026-12-08T14:00:00-06:00"))

    assert response.status_code == 200
    assert response.json()["start"] == "2026-12-08T20:00:00Z"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        pytest.param(
            {"points": [[40.0, -100.0 + index * 0.01] for index in range(HEATMAP_MAX_CELLS + 1)]},
            "points",
            id="one point too many",
        ),
        pytest.param({"points": []}, "points", id="no points"),
        pytest.param({"points": [[95.0, 0.0]]}, "points", id="latitude out of range"),
        pytest.param({"points": [[40.0, -200.0]]}, "points", id="longitude out of range"),
        pytest.param({"points": [[40.0]]}, "points", id="a point with one number"),
        pytest.param({"points": [["40", "-100"]]}, "points", id="a point of strings"),
        pytest.param({"points": "40,-100"}, "points", id="points not a list"),
        pytest.param({"hours": 24}, "hours", id="hours is not 48"),
        pytest.param({"start": "2026-12-08T20:30:00Z"}, "start", id="start not on the hour"),
        pytest.param({"start": "2026-12-08T20:00:00"}, "start", id="start without an offset"),
        pytest.param({"start": "tonight"}, "start", id="start not a time"),
        pytest.param({"start": None}, "start", id="start missing"),
        pytest.param({"start": "2026-12-08T17:00:00Z"}, "start", id="start over 2 hours ago"),
        pytest.param({"start": "2026-12-19T21:00:00Z"}, "start", id="start over 11 days ahead"),
        pytest.param({"load_lb": -1}, "load_lb", id="negative load"),
        pytest.param({"load_lb": 80_001}, "load_lb", id="load over the limit"),
        pytest.param({"load_lb": 1.5}, "load_lb", id="load not whole"),
        pytest.param({"load_lb": True}, "load_lb", id="load a boolean"),
    ],
)
def test_invalid_heatmap_input_is_a_400_that_names_the_field(api, changes, field):
    response = api(body(**changes))

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["message"] == "Please check the highlighted fields."
    assert list(error["details"]) == [field]


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(
            {"points": [[40.0, -100.0 + index * 0.01] for index in range(HEATMAP_MAX_CELLS)]},
            id="the most points allowed",
        ),
        pytest.param({"start": "2026-12-08T19:00:00Z"}, id="start within the last 2 hours"),
        pytest.param({"start": "2026-12-19T20:00:00Z"}, id="start 11 days ahead"),
        pytest.param({"load_lb": 0}, id="no load"),
        pytest.param({"load_lb": 80_000}, id="the heaviest load"),
    ],
)
def test_values_on_the_limits_are_accepted(api, changes):
    assert api(body(**changes)).status_code == 200


@pytest.mark.parametrize("payload", ["[1, 2]", '"text"', "{not json"])
def test_a_body_that_is_not_a_json_object_is_a_400(api, payload):
    response = Client().post("/api/heatmap", data=payload, content_type="application/json")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_a_weather_failure_is_reported_in_the_error_format(monkeypatch, api):
    def busy(start, points, load_lb):
        raise PlannerError("weather_rate_limited", retry_after_s=40)

    monkeypatch.setattr("planner.views.heatmap", busy)

    response = api(body())

    assert response.status_code == 503
    assert response.json()["error"] == {
        "code": "weather_rate_limited",
        "message": "The weather service is busy. Please try again shortly.",
        "details": {},
        "retry_after_s": 40,
    }
