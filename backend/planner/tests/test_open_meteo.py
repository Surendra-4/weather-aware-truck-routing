"""Open-Meteo forecast client, with HTTP mocked by ``responses``."""

import json
import logging
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
import responses

from planner.clients import open_meteo
from planner.domain.models import HourlySeries, WeatherSample, weather_key
from planner.errors import PlannerError
from planner.tests.fakes import load_fixture

pytestmark = pytest.mark.usefixtures("api")

DIRECT_URL = "https://api.open-meteo.com/v1/forecast"
RELAY_BASE = "https://truck-weather-relay.example.workers.dev"
RELAY_URL = RELAY_BASE + "/v1/forecast"
RELAY_KEY = "relay-test-key-0123456789"
START = datetime(2026, 12, 8, 20, tzinfo=UTC)
END = datetime(2026, 12, 8, 23, tzinfo=UTC)
CHICAGO = (41.8756, -87.6244)
DENVER = (39.7392, -104.9849)


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    """Start from a local setup: no relay address and no relay key."""
    monkeypatch.delenv("OPEN_METEO_BASE_URL", raising=False)
    monkeypatch.delenv("WEATHER_RELAY_KEY", raising=False)


@pytest.fixture
def relay(monkeypatch):
    """Send the client through the relay, as the deployed site does."""
    monkeypatch.setenv("OPEN_METEO_BASE_URL", RELAY_BASE)
    monkeypatch.setenv("WEATHER_RELAY_KEY", RELAY_KEY)


@pytest.fixture(autouse=True)
def slept(monkeypatch):
    """Replace the client's ``time.sleep`` and return the list of waits it was asked for."""
    waits: list[float] = []
    monkeypatch.setattr(open_meteo, "time", SimpleNamespace(sleep=waits.append))
    return waits


def _fields(request) -> dict[str, str]:
    """Return the forecast parameters of a request: the form body, or the query of a GET."""
    encoded = urlsplit(request.url).query if request.method == "GET" else request.body
    return dict(parse_qsl(encoded))


def _points_in(request) -> list[tuple[float, float]]:
    fields = _fields(request)
    latitudes = fields["latitude"].split(",")
    longitudes = fields["longitude"].split(",")
    return [(float(lat), float(lon)) for lat, lon in zip(latitudes, longitudes, strict=True)]


def _forecast(request) -> tuple[int, dict, str]:
    """Answer like Open-Meteo: one object per point, or a bare object for a single point.

    Each point's wind speed is its own latitude, so a test can tell which
    series was given to which point.
    """
    fields = _fields(request)
    first = datetime.fromisoformat(fields["start_hour"]).replace(tzinfo=UTC)
    last = datetime.fromisoformat(fields["end_hour"]).replace(tzinfo=UTC)
    hours = int((last - first).total_seconds() // 3600) + 1
    times = [int((first + timedelta(hours=index)).timestamp()) for index in range(hours)]
    items = [
        {
            "latitude": lat,
            "longitude": lon,
            "hourly": {
                "time": times,
                "wind_speed_10m": [lat] * hours,
                "wind_gusts_10m": [lat + 5] * hours,
                "rain": [0.0] * hours,
                "showers": [0.0] * hours,
                "snowfall": [0.0] * hours,
            },
        }
        for lat, lon in _points_in(request)
    ]
    return 200, {}, json.dumps(items[0] if len(items) == 1 else items)


def _serve(api, url: str = DIRECT_URL, method: str = responses.POST) -> None:
    api.add_callback(method, url, callback=_forecast)


def _grid(count: int) -> list[tuple[float, float]]:
    """Return ``count`` distinct points, a hundredth of a degree apart."""
    return [(30.0 + index // 100 * 0.01, -100.0 + index % 100 * 0.01) for index in range(count)]


def _rounded(points) -> list[tuple[float, float]]:
    return [weather_key(point) for point in points]


def _urls(api) -> list[tuple[str, str]]:
    return [(call.request.method, call.request.url.split("?")[0]) for call in api.calls]


# ---- the request ----


def test_post_body_holds_the_points_the_hourly_values_the_units_and_the_window(api):
    _serve(api)

    open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    request = api.calls[0].request
    assert request.method == "POST"
    assert request.url == DIRECT_URL
    assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert _fields(request) == {
        "latitude": "41.876,39.739",
        "longitude": "-87.624,-104.985",
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": "2026-12-08T20:00",
        "end_hour": "2026-12-08T23:00",
    }
    assert request.req_kwargs["timeout"] == 20


def test_window_hours_are_sent_in_utc(api):
    _serve(api)
    central = timezone(timedelta(hours=-6))

    open_meteo.fetch_hourly(
        [CHICAGO],
        datetime(2026, 12, 8, 14, tzinfo=central),
        datetime(2026, 12, 9, 2, tzinfo=central),
    )

    fields = _fields(api.calls[0].request)
    assert (fields["start_hour"], fields["end_hour"]) == ("2026-12-08T20:00", "2026-12-09T08:00")


# ---- the answer ----


def test_result_is_keyed_by_coordinates_rounded_to_3_decimals(api):
    _serve(api)

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    assert set(result) == {(41.876, -87.624), (39.739, -104.985)}
    series = result[(41.876, -87.624)]
    assert isinstance(series, HourlySeries)
    assert series.times == tuple(START + timedelta(hours=index) for index in range(4))
    # Each point reads the series that was returned in its own position.
    assert series.wind_mph == (41.876,) * 4
    assert result[(39.739, -104.985)].wind_mph == (39.739,) * 4


def test_a_single_object_answer_is_handled(api):
    api.add(responses.POST, DIRECT_URL, json=_fixture_points()[0])

    result = open_meteo.fetch_hourly([CHICAGO], START, END)

    assert list(result) == [(41.876, -87.624)]
    assert result[(41.876, -87.624)].wind_mph == (12.3, 13.0, 14.2, None)


def _fixture_points() -> list[dict]:
    return load_fixture("open_meteo_two_points.json")


def test_rain_is_rain_plus_showers_and_missing_values_follow_the_rules(api):
    api.add(responses.POST, DIRECT_URL, json=_fixture_points())

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    chicago = result[(41.876, -87.624)]
    assert chicago.sample_at(START) == WeatherSample(12.3, 21.0, 0.0, 0.0)
    assert chicago.sample_at(START + timedelta(hours=1)).rain_in_hr == 0.004
    # Hour 2: rain 0.07 + showers 0.03, no gust (the wind stands in), no snowfall value.
    assert chicago.sample_at(START + timedelta(hours=2)) == WeatherSample(14.2, 14.2, 0.1, 0.0)
    # Hour 3: neither wind value, so there is nothing to classify.
    with pytest.raises(PlannerError) as raised:
        chicago.sample_at(END)
    assert raised.value.code == "weather_unavailable"
    # The heatmap reads the same hour without failing: rain is the showers alone.
    assert chicago.raw_at(END) == (None, None, 0.02, 0.5)
    denver = result[(39.739, -104.985)]
    assert denver.sample_at(START + timedelta(hours=1)) == WeatherSample(31.0, 46.2, 0.0, 0.6)


def test_points_that_round_to_the_same_place_are_requested_once(api):
    _serve(api)

    result = open_meteo.fetch_hourly(
        [(41.87561, -87.62442), (41.87564, -87.62438), CHICAGO, DENVER], START, END
    )

    assert _points_in(api.calls[0].request) == [(41.876, -87.624), (39.739, -104.985)]
    assert len(result) == 2


# ---- chunks ----


def test_650_points_make_3_calls_one_after_another(api):
    _serve(api)
    points = _grid(650)

    result = open_meteo.fetch_hourly(points, START, END)

    assert _urls(api) == [("POST", DIRECT_URL)] * 3
    requested = [_points_in(call.request) for call in api.calls]
    assert [len(chunk) for chunk in requested] == [300, 300, 50]
    # The chunks follow the order of the points, with none left out or repeated.
    assert [point for chunk in requested for point in chunk] == _rounded(points)
    assert len(result) == 650
    assert all(result[(lat, lon)].wind_mph[0] == lat for lat, lon in _rounded(points))


def test_exactly_300_points_fit_in_one_call(api):
    _serve(api)

    open_meteo.fetch_hourly(_grid(300), START, END)

    assert len(api.calls) == 1


# ---- cache ----


def test_cached_points_are_not_requested_again(api):
    _serve(api)

    first = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)
    second = open_meteo.fetch_hourly([DENVER, CHICAGO], START, END)

    assert len(api.calls) == 1
    assert second == first


def test_a_partly_cached_set_requests_only_the_missing_points(api):
    _serve(api)
    boulder = (40.015, -105.2705)
    open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    result = open_meteo.fetch_hourly([CHICAGO, boulder, DENVER], START, END)

    assert len(api.calls) == 2
    assert _points_in(api.calls[1].request) == [(40.015, -105.27)]
    assert set(result) == {(41.876, -87.624), (40.015, -105.27), (39.739, -104.985)}


def test_another_window_is_requested_again(api):
    _serve(api)

    open_meteo.fetch_hourly([CHICAGO], START, END)
    open_meteo.fetch_hourly([CHICAGO], START, END + timedelta(hours=1))

    assert len(api.calls) == 2


def test_a_failed_request_is_not_cached(api):
    api.add(responses.POST, DIRECT_URL, status=500)
    _serve(api)
    with pytest.raises(PlannerError):
        open_meteo.fetch_hourly([CHICAGO], START, END)

    result = open_meteo.fetch_hourly([CHICAGO], START, END)

    assert len(api.calls) == 2
    assert list(result) == [(41.876, -87.624)]


# ---- rate limit ----


@pytest.mark.parametrize("retry_after", ["2", "3", "0", "1.5"])
def test_a_short_retry_after_waits_and_retries_once(api, slept, retry_after):
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": retry_after})
    _serve(api)

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    assert len(api.calls) == 2
    assert slept == [int(float(retry_after))]
    assert len(result) == 2


@pytest.mark.parametrize(("retry_after", "seconds"), [("40", 40), ("4", 4), ("3600", 3_600)])
def test_a_long_retry_after_raises_weather_rate_limited_with_that_wait(
    api, slept, retry_after, seconds
):
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": retry_after})

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_rate_limited"
    assert raised.value.retry_after_s == seconds
    assert slept == []
    assert len(api.calls) == 1


@pytest.mark.parametrize("headers", [{}, {"Retry-After": "soon"}], ids=["missing", "unreadable"])
def test_a_429_without_a_usable_retry_after_asks_for_60_seconds(api, slept, headers):
    api.add(responses.POST, DIRECT_URL, status=429, headers=headers)

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_rate_limited"
    assert raised.value.retry_after_s == 60
    assert slept == []


def test_a_second_429_after_the_retry_raises_weather_rate_limited(api, slept):
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": "2"})
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": "1"})
    _serve(api)  # would answer a third request, which must not be made

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_rate_limited"
    assert raised.value.retry_after_s == 1
    assert slept == [2]
    assert len(api.calls) == 2


def test_a_rate_limit_is_not_cached(api):
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": "40"})
    _serve(api)
    with pytest.raises(PlannerError):
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert len(open_meteo.fetch_hourly([CHICAGO], START, END)) == 1


# ---- relay ----


def test_relay_requests_carry_the_relay_key(api, relay):
    _serve(api, RELAY_URL)

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    assert _urls(api) == [("POST", RELAY_URL)]
    assert api.calls[0].request.headers["X-Relay-Key"] == RELAY_KEY
    assert len(result) == 2


def test_relay_address_and_key_come_from_the_environment(api, monkeypatch):
    monkeypatch.setenv("OPEN_METEO_BASE_URL", RELAY_BASE + "/")
    monkeypatch.setenv("WEATHER_RELAY_KEY", RELAY_KEY)
    _serve(api, RELAY_URL)

    open_meteo.fetch_hourly([CHICAGO], START, END)

    assert _urls(api) == [("POST", RELAY_URL)]
    assert api.calls[0].request.headers["X-Relay-Key"] == RELAY_KEY


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param({"status": 503}, id="503"),
        pytest.param({"status": 403}, id="403"),
        pytest.param({"status": 500}, id="500"),
        pytest.param({"status": 502}, id="502"),
        pytest.param({"body": requests.ConnectionError("refused")}, id="connection error"),
    ],
)
def test_a_relay_failure_is_retried_directly_without_the_relay_key(api, relay, failure):
    api.add(responses.POST, RELAY_URL, **failure)
    _serve(api, DIRECT_URL)

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    assert _urls(api) == [("POST", RELAY_URL), ("POST", DIRECT_URL)]
    relay_request, direct_request = (call.request for call in api.calls)
    assert relay_request.headers["X-Relay-Key"] == RELAY_KEY
    assert "X-Relay-Key" not in direct_request.headers
    assert _fields(direct_request) == _fields(relay_request)
    assert len(result) == 2


def test_relay_and_direct_both_failing_is_weather_unavailable(api, relay):
    api.add(responses.POST, RELAY_URL, status=503)
    api.add(responses.POST, DIRECT_URL, status=503)

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_unavailable"
    assert _urls(api) == [("POST", RELAY_URL), ("POST", DIRECT_URL)]


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param({"status": 503}, id="503"),
        pytest.param({"body": requests.ConnectionError("refused")}, id="connection error"),
    ],
)
def test_a_rate_limit_from_the_direct_request_is_reported_with_its_wait(api, relay, failure):
    api.add(responses.POST, RELAY_URL, **failure)
    api.add(responses.POST, DIRECT_URL, status=429, headers={"Retry-After": "7"})

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_rate_limited"
    assert raised.value.retry_after_s == 7
    # One direct request, and no waiting on it.
    assert _urls(api) == [("POST", RELAY_URL), ("POST", DIRECT_URL)]


def test_a_relay_rate_limit_is_passed_on_not_bypassed(api, relay):
    api.add(responses.POST, RELAY_URL, status=429, headers={"Retry-After": "40"})

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_rate_limited"
    assert raised.value.retry_after_s == 40
    assert _urls(api) == [("POST", RELAY_URL)]


def test_the_default_address_never_gets_the_relay_key(api, monkeypatch):
    monkeypatch.setenv("WEATHER_RELAY_KEY", RELAY_KEY)
    _serve(api)

    open_meteo.fetch_hourly([CHICAGO], START, END)

    assert _urls(api) == [("POST", DIRECT_URL)]
    assert all("X-Relay-Key" not in call.request.headers for call in api.calls)


# ---- POST rejected: fall back to GET ----


def test_a_400_on_post_falls_back_to_get_with_the_same_parameters(api):
    api.add(responses.POST, DIRECT_URL, status=400, json={"error": True, "reason": "No POST."})
    _serve(api, method=responses.GET)

    result = open_meteo.fetch_hourly([CHICAGO, DENVER], START, END)

    assert _urls(api) == [("POST", DIRECT_URL), ("GET", DIRECT_URL)]
    post, get = (call.request for call in api.calls)
    assert _fields(get) == _fields(post)
    assert set(result) == {(41.876, -87.624), (39.739, -104.985)}


def test_the_get_fallback_sends_at_most_100_points_per_request(api):
    api.add(responses.POST, DIRECT_URL, status=400, json={"error": True, "reason": "No POST."})
    _serve(api, method=responses.GET)
    points = _grid(250)

    result = open_meteo.fetch_hourly(points, START, END)

    gets = [call.request for call in api.calls if call.request.method == "GET"]
    assert [len(_points_in(request)) for request in gets] == [100, 100, 50]
    assert [point for request in gets for point in _points_in(request)] == _rounded(points)
    assert len(result) == 250
    assert all(result[(lat, lon)].wind_mph[0] == lat for lat, lon in _rounded(points))


def test_a_get_fallback_that_is_also_rejected_is_weather_unavailable(api):
    rejection = {"error": True, "reason": "Latitude must be in range of -90 to 90."}
    api.add(responses.POST, DIRECT_URL, status=400, json=rejection)
    api.add(responses.GET, DIRECT_URL, status=400, json=rejection)

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_unavailable"


# ---- other failures ----


def test_a_timeout_raises_upstream_timeout(api):
    api.add(responses.POST, DIRECT_URL, body=requests.Timeout("timed out"))

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "upstream_timeout"
    assert len(api.calls) == 1


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({"status": 500}, id="server error"),
        pytest.param({"status": 404}, id="not found"),
        pytest.param({"body": requests.ConnectionError("refused")}, id="connection error"),
        pytest.param({"body": "<html>busy</html>"}, id="not JSON"),
        pytest.param({"json": {"error": True, "reason": "Bad variable."}}, id="error body"),
        pytest.param({"json": []}, id="no series"),
    ],
)
def test_other_failures_are_weather_unavailable(api, answer):
    api.add(responses.POST, DIRECT_URL, **answer)

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert raised.value.code == "weather_unavailable"


def test_fewer_series_than_points_is_weather_unavailable(api):
    api.add(responses.POST, DIRECT_URL, json=_fixture_points())

    with pytest.raises(PlannerError) as raised:
        open_meteo.fetch_hourly([CHICAGO, DENVER, (40.015, -105.2705)], START, END)

    assert raised.value.code == "weather_unavailable"


# ---- what the log keeps of a failure ----


def _warnings(caplog) -> list[str]:
    """Return the client's warnings. None of them may hold an address or an answer's text."""
    assert DIRECT_URL not in caplog.text
    assert "hand-made answer" not in caplog.text
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == open_meteo.__name__ and record.levelno == logging.WARNING
    ]


def test_a_wait_for_a_rate_limit_is_logged_with_its_status(api, caplog):
    api.add(
        responses.POST,
        DIRECT_URL,
        status=429,
        headers={"Retry-After": "2"},
        body="hand-made answer",
    )
    _serve(api)

    open_meteo.fetch_hourly([CHICAGO], START, END)

    assert _warnings(caplog) == [
        "The weather request was rate limited (HTTP 429). Waiting 2 s to ask once more."
    ]


def test_a_post_sent_again_as_a_get_is_logged_with_its_status(api, caplog):
    api.add(responses.POST, DIRECT_URL, status=400, body="hand-made answer")
    _serve(api, method=responses.GET)

    open_meteo.fetch_hourly([CHICAGO], START, END)

    assert _warnings(caplog) == [
        "The weather request was rejected as a POST (HTTP 400). Sending it again as a GET."
    ]


@pytest.mark.parametrize("status", [404, 500])
def test_a_failure_by_http_status_is_logged_with_that_status(api, caplog, status):
    api.add(responses.POST, DIRECT_URL, status=status, body="hand-made answer")

    with pytest.raises(PlannerError):
        open_meteo.fetch_hourly([CHICAGO], START, END)

    assert _warnings(caplog) == [
        f"The weather request failed (HTTP {status}). Reporting the weather as unavailable."
    ]
