"""TomTom truck routing client, with HTTP mocked by ``responses`` (PLAN.md M3.1)."""

import json
import logging
import re
import traceback
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
import responses

from planner.clients import tomtom
from planner.domain.geo import cumulative_distances
from planner.domain.models import Place, RawRoute
from planner.errors import PlannerError

KEY = "tt-test-key-0123456789abcdef"
NOW = datetime(2026, 12, 8, 18, 0, tzinfo=UTC)
DEPART = datetime(2026, 12, 8, 20, 0, tzinfo=UTC)
ORIGIN = Place("Chicago, IL", 41.8756, -87.6244)
DESTINATION = Place("Denver, CO", 39.7392, -104.9849)
ROUTE_URL = (
    "https://api.tomtom.com/routing/1/calculateRoute/41.87560,-87.62440:39.73920,-104.98490/json"
)
ANY_ROUTE_URL = re.compile(r"https://api\.tomtom\.com/routing/1/calculateRoute/.+/json")
FIXTURES = Path(__file__).parent / "fixtures"
# What a real ``requests`` error says: it quotes the URL, and the URL holds the key.
LEAKY_TEXT = (
    "HTTPSConnectionPool(host='api.tomtom.com', port=443): Max retries exceeded with url: "
    f"/routing/1/calculateRoute/41.87560,-87.62440:39.73920,-104.98490/json?key={KEY}"
)


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    """Give the client a key that is not the real one from ``.env``."""
    monkeypatch.setenv("TOMTOM_API_KEY", KEY)


@pytest.fixture(autouse=True)
def api():
    """Mock every HTTP call. A request nothing was registered for cannot reach TomTom."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _line(lat: float, count: int = 21) -> list[tuple[float, float]]:
    """Return a west-to-east road of ``count`` points at a latitude, about 106 miles long."""
    return [(lat, -100.0 + 2.0 * step / (count - 1)) for step in range(count)]


def _route(points, *, length_m=None, duration_s=None, progress=None, delay_s=None) -> dict:
    """Return one route in TomTom's response shape. Its length defaults to the line's own."""
    if length_m is None:
        length_m = round(cumulative_distances(points)[-1])
    if duration_s is None:
        duration_s = round(length_m / 25)
    summary = {"lengthInMeters": length_m, "travelTimeInSeconds": duration_s}
    if delay_s is not None:
        summary["trafficDelayInSeconds"] = delay_s
    route = {
        "summary": summary,
        "legs": [{"points": [{"latitude": lat, "longitude": lon} for lat, lon in points]}],
    }
    if progress is not None:
        route["progress"] = progress
    return route


def _ok(*routes: dict) -> tuple[int, dict]:
    return 200, {"routes": list(routes)}


def _error(status: int, code: str | None = None) -> tuple[int, dict]:
    body = {"detailedError": {"code": code, "message": "Hand-made error."}} if code else {}
    return status, body


THREE_ROUTES = _ok(_route(_line(40.0)), _route(_line(40.5)), _route(_line(41.0)))


def _params(request) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(request.url).query)


def _kind(request) -> str:
    """Name a route request: the main one, the retry for a single route, or a fallback."""
    params = dict(_params(request))
    if params.get("avoid") == "tollRoads":
        return "tollRoads"
    if params["routeType"] != "fastest":
        return params["routeType"]
    return "main" if params["maxAlternatives"] == "2" else "single"


def _serve(api, answers: dict) -> list[str]:
    """Answer route requests by kind and return the list the kinds are recorded in.

    An answer is ``(status, body)`` or an exception to raise. A request of a
    kind that has no answer fails the test.
    """
    seen: list[str] = []

    def callback(request):
        kind = _kind(request)
        seen.append(kind)
        if kind not in answers:
            raise AssertionError(f"unexpected {kind} request")
        answer = answers[kind]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return status, {}, json.dumps(body)

    api.add_callback(responses.GET, ANY_ROUTE_URL, callback=callback)
    return seen


def _fetch(*, origin=ORIGIN, destination=DESTINATION, depart_at=DEPART, load_lb=42_000, now=NOW):
    return tomtom.fetch_routes(origin, destination, depart_at, load_lb, now=now)


def _first_route(api, route: dict) -> RawRoute:
    """Parse ``route`` by serving it as the first of three, so no fallback is requested."""
    _serve(api, {"main": _ok(route, _route(_line(40.5)), _route(_line(41.0)))})
    return _fetch()[0]


def _flat(knots) -> list[float]:
    return [value for knot in knots for value in knot]


def _assert_valid_knots(route: RawRoute) -> None:
    """Knots start at (0, 0), end at (length, duration) and never run backwards."""
    assert route.progress[0] == (0.0, 0.0)
    assert route.progress[-1] == (route.length_m, route.duration_s)
    distances = [distance for distance, _ in route.progress]
    seconds = [time for _, time in route.progress]
    assert distances == sorted(set(distances))
    assert seconds == sorted(seconds)


# ---- the request ----


def test_route_request_matches_the_plan(api):
    seen = _serve(api, {"main": THREE_ROUTES})

    _fetch()

    assert seen == ["main"]
    request = api.calls[0].request
    assert request.method == "GET"
    assert request.url.split("?")[0] == ROUTE_URL
    assert sorted(_params(request)) == sorted(
        [
            ("key", KEY),
            ("maxAlternatives", "2"),
            ("travelMode", "truck"),
            ("vehicleCommercial", "true"),
            # 42,000 lb of cargo + 35,000 lb of truck = 77,000 lb.
            ("vehicleWeight", "34927"),
            ("traffic", "true"),
            ("routeType", "fastest"),
            ("routeRepresentation", "polyline"),
            ("extendedRouteRepresentation", "distance"),
            ("extendedRouteRepresentation", "travelTime"),
            ("departAt", "2026-12-08T20:00:00+00:00"),
        ]
    )
    # The "+" of the offset must be percent-encoded, or TomTom reads it as a space.
    assert "departAt=2026-12-08T20%3A00%3A00%2B00%3A00" in request.url
    assert request.req_kwargs["timeout"] == 30


def test_path_coordinates_are_rounded_to_5_decimals(api):
    _serve(api, {"main": THREE_ROUTES})

    _fetch(
        origin=Place("Origin", 41.875612, -87.624449),
        destination=Place("Destination", 39.7392, -104.984941),
    )

    assert urlsplit(api.calls[0].request.url).path == (
        "/routing/1/calculateRoute/41.87561,-87.62445:39.73920,-104.98494/json"
    )


def test_request_has_no_depart_at_when_leaving_in_2_minutes(api):
    _serve(api, {"main": THREE_ROUTES})

    _fetch(depart_at=NOW + timedelta(minutes=2))

    assert "departAt" not in dict(_params(api.calls[0].request))


@pytest.mark.parametrize(
    ("lead", "sent"),
    [
        (timedelta(0), False),
        (timedelta(minutes=2), False),
        (timedelta(minutes=4, seconds=59), False),
        (timedelta(minutes=5), True),
        (timedelta(hours=2), True),
        (timedelta(days=9), True),
    ],
)
def test_depart_at_is_sent_only_from_5_minutes_ahead(lead, sent):
    params = dict(tomtom.route_params(NOW + lead, 42_000, alternatives=2, now=NOW))

    assert ("departAt" in params) is sent


def test_depart_at_is_sent_in_utc_with_whole_seconds():
    central = timezone(timedelta(hours=-6))
    depart_at = datetime(2026, 12, 8, 14, 0, 0, 123_456, tzinfo=central)

    params = dict(tomtom.route_params(depart_at, 42_000, alternatives=2, now=NOW))

    assert params["departAt"] == "2026-12-08T20:00:00+00:00"


def test_route_params_do_not_hold_the_key():
    params = tomtom.route_params(DEPART, 42_000, alternatives=2, now=NOW)

    assert "key" not in dict(params)
    assert KEY not in str(params)


def test_route_params_take_fallback_options():
    toll = tomtom.route_params(DEPART, 42_000, alternatives=0, now=NOW, avoid="tollRoads")
    short = tomtom.route_params(DEPART, 42_000, alternatives=0, now=NOW, routeType="short")

    assert ("avoid", "tollRoads") in toll
    assert ("routeType", "fastest") in toll
    assert ("maxAlternatives", 0) in toll
    # A route type replaces "fastest"; it is not sent twice.
    assert [value for name, value in short if name == "routeType"] == ["short"]


@pytest.mark.parametrize(
    ("load_lb", "kilograms"),
    [
        (0, 15_876),  # the empty truck: 35,000 lb
        (42_000, 34_927),  # 77,000 lb
        (45_000, 36_287),  # exactly the 80,000 lb cap
        (50_000, 36_287),  # capped at 80,000 lb
        (80_000, 36_287),
    ],
)
def test_vehicle_weight_is_cargo_plus_the_truck_capped_at_80000_lb(load_lb, kilograms):
    assert tomtom.gross_weight_kg(load_lb) == kilograms
    params = dict(tomtom.route_params(DEPART, load_lb, alternatives=2, now=NOW))
    assert params["vehicleWeight"] == kilograms


# ---- parsing ----


def test_three_route_response_parses_into_three_raw_routes(api):
    api.add(responses.GET, ROUTE_URL, json=_fixture("tomtom_three_routes.json"))

    routes = _fetch()

    assert len(api.calls) == 1
    assert all(isinstance(route, RawRoute) for route in routes)
    assert [(route.length_m, route.duration_s, route.traffic_delay_s) for route in routes] == [
        (1_614_800.0, 54_120.0, 420.0),
        (1_756_000.0, 60_300.0, 0.0),  # trafficDelayInSeconds is absent
        (1_973_500.0, 68_400.0, 0.0),
    ]
    assert [len(route.points) for route in routes] == [6, 6, 6]
    for route in routes:
        assert route.points[0] == (41.8756, -87.6244)
        assert route.points[-1] == (39.7392, -104.9849)
        _assert_valid_knots(route)
    assert routes[0].progress == (
        (0.0, 0.0),
        (268_400.0, 9_000.0),
        (752_500.0, 25_200.0),
        (1_189_000.0, 39_800.0),
        (1_419_900.0, 47_500.0),
        (1_614_800.0, 54_120.0),
    )
    assert routes[1].progress == ((0.0, 0.0), (1_061_800.0, 36_400.0), (1_756_000.0, 60_300.0))


def test_sparse_progress_keeps_the_knots_it_has(api):
    progress = [
        {"pointIndex": 0, "travelTimeInSeconds": 0, "distanceInMeters": 0},
        {"pointIndex": 7, "travelTimeInSeconds": 2_900, "distanceInMeters": 60_000},
        {"pointIndex": 20, "travelTimeInSeconds": 7_200, "distanceInMeters": 170_000},
    ]

    route = _first_route(
        api, _route(_line(40.0), length_m=170_000, duration_s=7_200, progress=progress)
    )

    assert route.progress == ((0.0, 0.0), (60_000.0, 2_900.0), (170_000.0, 7_200.0))


def test_progress_without_distances_takes_them_from_the_geometry(api):
    points = _line(40.0)
    progress = [
        {"pointIndex": 0, "travelTimeInSeconds": 0},
        {"pointIndex": 10, "travelTimeInSeconds": 3_000},
        {"pointIndex": 20, "travelTimeInSeconds": 6_800},
    ]

    route = _first_route(api, _route(points, duration_s=6_800, progress=progress))

    _assert_valid_knots(route)
    halfway = [knot for knot in route.progress if knot[1] == 3_000.0]
    assert len(halfway) == 1
    assert halfway[0][0] == pytest.approx(route.length_m / 2, rel=1e-3)


def test_progress_without_distances_is_scaled_to_the_route_length(api):
    points = _line(40.0)
    # The road is 10% longer than the straight lines between its points.
    length_m = round(cumulative_distances(points)[-1] * 1.1)
    progress = [
        {"pointIndex": 0, "travelTimeInSeconds": 0},
        {"pointIndex": 10, "travelTimeInSeconds": 3_000},
        {"pointIndex": 20, "travelTimeInSeconds": 7_200},
    ]

    route = _first_route(
        api, _route(points, length_m=length_m, duration_s=7_200, progress=progress)
    )

    assert _flat(route.progress) == pytest.approx(
        [0, 0, length_m / 2, 3_000, length_m, 7_200], rel=1e-6
    )


@pytest.mark.parametrize("progress", [None, [], "absent"])
def test_missing_progress_gives_constant_speed_knots(api, progress):
    item = _route(_line(40.0), length_m=170_000, duration_s=7_200)
    if progress != "absent":
        item["progress"] = progress

    route = _first_route(api, item)

    assert route.progress == ((0.0, 0.0), (170_000.0, 7_200.0))


def test_progress_is_sorted_and_a_knot_whose_time_runs_backwards_is_dropped(api):
    progress = [
        {"pointIndex": 9, "travelTimeInSeconds": 3_000, "distanceInMeters": 90_000},
        {"pointIndex": 3, "travelTimeInSeconds": 1_000, "distanceInMeters": 30_000},
        {"pointIndex": 6, "travelTimeInSeconds": 900, "distanceInMeters": 60_000},
    ]

    route = _first_route(
        api, _route(_line(40.0), length_m=170_000, duration_s=7_200, progress=progress)
    )

    assert route.progress == (
        (0.0, 0.0),
        (30_000.0, 1_000.0),
        (90_000.0, 3_000.0),
        (170_000.0, 7_200.0),
    )


def test_first_and_last_knots_are_always_the_route_totals(api):
    progress = [
        # Starts late, and its last entry is half a metre short of the end.
        {"pointIndex": 0, "travelTimeInSeconds": 40, "distanceInMeters": 0},
        {"pointIndex": 10, "travelTimeInSeconds": 3_600, "distanceInMeters": 85_000},
        {"pointIndex": 20, "travelTimeInSeconds": 7_190, "distanceInMeters": 169_999.5},
    ]

    route = _first_route(
        api, _route(_line(40.0), length_m=170_000, duration_s=7_200, progress=progress)
    )

    assert route.progress == ((0.0, 0.0), (85_000.0, 3_600.0), (170_000.0, 7_200.0))


def test_knots_beyond_the_route_totals_are_dropped(api):
    progress = [
        {"pointIndex": 5, "travelTimeInSeconds": 9_999, "distanceInMeters": 40_000},
        {"pointIndex": 10, "travelTimeInSeconds": 3_600, "distanceInMeters": 85_000},
        {"pointIndex": 20, "travelTimeInSeconds": 7_100, "distanceInMeters": 190_000},
    ]

    route = _first_route(
        api, _route(_line(40.0), length_m=170_000, duration_s=7_200, progress=progress)
    )

    assert route.progress == ((0.0, 0.0), (85_000.0, 3_600.0), (170_000.0, 7_200.0))


def test_points_of_every_leg_are_joined_in_order(api):
    points = _line(40.0, 5)
    item = _route(points)
    item["legs"] = [
        {"points": [{"latitude": lat, "longitude": lon} for lat, lon in points[:3]]},
        {"points": [{"latitude": lat, "longitude": lon} for lat, lon in points[3:]]},
    ]

    route = _first_route(api, item)

    assert route.points == tuple(points)


def test_traffic_delay_is_read_and_defaults_to_zero(api):
    _serve(
        api,
        {
            "main": _ok(
                _route(_line(40.0), delay_s=420),
                _route(_line(40.5)),
                _route(_line(41.0), delay_s=0),
            )
        },
    )

    assert [route.traffic_delay_s for route in _fetch()] == [420.0, 0.0, 0.0]


def test_a_route_without_usable_geometry_is_left_out(api):
    one_point = _route(_line(39.0)[:1], length_m=1_000, duration_s=60)
    no_length = _route(_line(39.5), length_m=0, duration_s=60)
    _serve(api, {"main": _ok(one_point, no_length, *THREE_ROUTES[1]["routes"])})

    routes = _fetch()

    assert [route.points[0][0] for route in routes] == [40.0, 40.5, 41.0]


def test_at_most_three_routes_are_returned(api):
    _serve(api, {"main": _ok(*[_route(_line(40.0 + index)) for index in range(5)])})

    assert [route.points[0][0] for route in _fetch()] == [40.0, 41.0, 42.0]


# ---- fewer than three routes ----


def test_one_route_triggers_the_fallbacks_in_order_and_stops_at_three(api):
    seen = _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": _ok(_route(_line(40.5))),
            "short": _ok(_route(_line(41.0))),
            # "eco" has no answer: asking for it would fail the test.
        },
    )

    routes = _fetch()

    assert seen == ["main", "tollRoads", "short"]
    # TomTom's own route first, then the fallbacks in the order they were found.
    assert [route.points[0][0] for route in routes] == [40.0, 40.5, 41.0]


def test_fallback_requests_ask_for_one_route_and_keep_the_other_parameters(api):
    _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": _ok(_route(_line(40.0))),
            "short": _ok(_route(_line(40.0))),
            "eco": _ok(_route(_line(40.0))),
        },
    )

    _fetch()

    main, toll, short, eco = (call.request for call in api.calls)
    assert ("avoid", "tollRoads") in _params(toll)
    assert ("routeType", "fastest") in _params(toll)
    assert [value for name, value in _params(short) if name == "routeType"] == ["short"]
    assert [value for name, value in _params(eco) if name == "routeType"] == ["eco"]
    unchanged = {"avoid", "routeType", "maxAlternatives"}
    for request in (toll, short, eco):
        assert ("maxAlternatives", "0") in _params(request)
        assert request.url.split("?")[0] == ROUTE_URL
        assert sorted(pair for pair in _params(request) if pair[0] not in unchanged) == sorted(
            pair for pair in _params(main) if pair[0] not in unchanged
        )
        assert request.req_kwargs["timeout"] == 15


def test_two_routes_need_only_one_fallback(api):
    seen = _serve(
        api,
        {
            "main": _ok(_route(_line(40.0)), _route(_line(40.5))),
            "tollRoads": _ok(_route(_line(41.0))),
        },
    )

    assert len(_fetch()) == 3
    assert seen == ["main", "tollRoads"]


def test_three_routes_need_no_fallback(api):
    seen = _serve(api, {"main": THREE_ROUTES})

    assert len(_fetch()) == 3
    assert seen == ["main"]


def test_a_duplicate_candidate_is_rejected(api):
    seen = _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": _ok(_route(_line(40.0))),  # the same road as the main route
            "short": _ok(_route(_line(40.5))),
            "eco": _ok(_route(_line(40.5, count=41))),  # the same road as "short"
        },
    )

    routes = _fetch()

    assert seen == ["main", "tollRoads", "short", "eco"]
    assert [route.points[0][0] for route in routes] == [40.0, 40.5]
    assert len(routes[1].points) == 21


def test_a_failing_candidate_is_skipped_and_never_fails_the_plan(api):
    seen = _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": _error(500),
            "short": requests.Timeout("timed out"),
            "eco": _ok(_route(_line(41.0))),
        },
    )

    routes = _fetch()

    assert seen == ["main", "tollRoads", "short", "eco"]
    assert [route.points[0][0] for route in routes] == [40.0, 41.0]


def test_candidates_with_no_route_or_a_rate_limit_leave_the_routes_that_exist(api):
    seen = _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": _error(400, "NO_ROUTE_FOUND"),
            "short": _error(429),
            "eco": _ok(),
        },
    )

    routes = _fetch()

    assert seen == ["main", "tollRoads", "short", "eco"]
    assert len(routes) == 1


# ---- errors ----


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        pytest.param((400, _fixture("tomtom_no_route.json")), "no_route_found", id="no route"),
        pytest.param(_error(400, "MAP_MATCHING_FAILURE"), "no_route_found", id="map matching"),
        pytest.param(_error(200, "NO_ROUTE_FOUND"), "no_route_found", id="no route with 200"),
        pytest.param(_error(429), "routing_rate_limited", id="429"),
        pytest.param(_error(403), "routing_unavailable", id="403"),
        pytest.param(_error(500), "routing_unavailable", id="500"),
        pytest.param(_error(400, "BAD_INPUT"), "routing_unavailable", id="other 400"),
        pytest.param(requests.ConnectionError("refused"), "routing_unavailable", id="connection"),
    ],
)
def test_a_failed_main_request_raises_its_error_code_without_a_retry(api, answer, code):
    seen = _serve(api, {"main": answer})

    with pytest.raises(PlannerError) as raised:
        _fetch()

    assert raised.value.code == code
    assert seen == ["main"]


def test_rate_limit_asks_the_driver_to_wait_a_minute(api):
    _serve(api, {"main": _error(429)})

    with pytest.raises(PlannerError) as raised:
        _fetch()

    assert raised.value.retry_after_s == 60


@pytest.mark.parametrize(
    "first_answer",
    [
        pytest.param(requests.Timeout("timed out"), id="timeout"),
        pytest.param(_error(400, "COMPUTE_TIME_LIMIT_EXCEEDED"), id="compute time limit"),
    ],
)
def test_a_timeout_retries_once_without_alternatives_then_runs_the_fallbacks(api, first_answer):
    seen = _serve(
        api,
        {
            "main": first_answer,
            "single": _ok(_route(_line(40.0))),
            "tollRoads": _ok(_route(_line(40.5))),
            "short": _ok(_route(_line(41.0))),
        },
    )

    routes = _fetch()

    assert seen == ["main", "single", "tollRoads", "short"]
    assert len(routes) == 3
    retry = api.calls[1].request
    assert ("maxAlternatives", "0") in _params(retry)
    assert ("routeType", "fastest") in _params(retry)
    assert retry.req_kwargs["timeout"] == 30


def test_two_timeouts_raise_upstream_timeout(api):
    seen = _serve(
        api, {"main": requests.Timeout("timed out"), "single": requests.Timeout("timed out")}
    )

    with pytest.raises(PlannerError) as raised:
        _fetch()

    assert raised.value.code == "upstream_timeout"
    assert seen == ["main", "single"]


def test_no_route_from_any_request_is_no_route_found(api):
    seen = _serve(api, {"main": _ok(), "tollRoads": _ok(), "short": _ok(), "eco": _ok()})

    with pytest.raises(PlannerError) as raised:
        _fetch()

    assert raised.value.code == "no_route_found"
    assert seen == ["main", "tollRoads", "short", "eco"]


# ---- the key stays secret ----


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(requests.ConnectionError(LEAKY_TEXT), id="connection error"),
        pytest.param(requests.Timeout(LEAKY_TEXT), id="timeout"),
        pytest.param(_error(403), id="403"),
        pytest.param(_error(500), id="500"),
        pytest.param(_error(429), id="429"),
        pytest.param(_error(400, "NO_ROUTE_FOUND"), id="no route"),
    ],
)
def test_the_key_is_in_no_error_message_cause_or_log_record(api, caplog, answer):
    caplog.set_level(logging.DEBUG)
    _serve(api, {"main": answer, "single": answer})

    with pytest.raises(PlannerError) as raised:
        _fetch()

    error = raised.value
    assert KEY not in str(error)
    assert KEY not in error.message
    assert KEY not in repr(error.args)
    assert error.__cause__ is None
    # What a logger would print for this error, chained exceptions included.
    assert KEY not in "".join(traceback.format_exception(error))
    assert KEY not in caplog.text
    assert all(KEY not in record.getMessage() for record in caplog.records)


def test_the_key_is_not_logged_when_fallback_requests_fail(api, caplog):
    caplog.set_level(logging.DEBUG)
    _serve(
        api,
        {
            "main": _ok(_route(_line(40.0))),
            "tollRoads": requests.ConnectionError(LEAKY_TEXT),
            "short": requests.Timeout(LEAKY_TEXT),
            "eco": _error(403),
        },
    )

    assert len(_fetch()) == 1
    assert KEY not in caplog.text


@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_missing_key_is_routing_unavailable_without_any_http_call(
    api, monkeypatch, caplog, value
):
    if value is None:
        monkeypatch.delenv("TOMTOM_API_KEY")
    else:
        monkeypatch.setenv("TOMTOM_API_KEY", value)
    seen = _serve(api, {"main": THREE_ROUTES})

    with pytest.raises(PlannerError) as raised:
        _fetch()

    assert raised.value.code == "routing_unavailable"
    assert seen == []
    assert len(api.calls) == 0
    # The server log says why, so a missing key is not mistaken for an outage.
    assert "TOMTOM_API_KEY is not set" in caplog.text


# ---- cache ----


def test_a_repeated_identical_call_makes_no_http_request(api):
    seen = _serve(api, {"main": THREE_ROUTES})

    first = _fetch()
    second = _fetch()

    assert seen == ["main"]
    assert second == first


def test_departures_within_the_same_hour_share_the_cached_routes(api):
    seen = _serve(api, {"main": THREE_ROUTES})

    _fetch(depart_at=DEPART)
    _fetch(depart_at=DEPART + timedelta(minutes=40))

    assert seen == ["main"]


@pytest.mark.parametrize(
    "change",
    [
        pytest.param({"depart_at": DEPART + timedelta(hours=1)}, id="another hour"),
        pytest.param({"load_lb": 20_000}, id="another weight"),
        pytest.param({"destination": Place("Boulder, CO", 40.015, -105.2705)}, id="another place"),
    ],
)
def test_a_different_trip_is_requested_again(api, change):
    seen = _serve(api, {"main": THREE_ROUTES})

    _fetch()
    _fetch(**change)

    assert seen == ["main", "main"]


def test_a_failed_request_is_not_cached(api):
    answers = {"main": _error(500)}
    seen = _serve(api, answers)
    with pytest.raises(PlannerError):
        _fetch()

    answers["main"] = THREE_ROUTES
    routes = _fetch()

    assert seen == ["main", "main"]
    assert len(routes) == 3


# ---- duplicate test ----


def _raw(points) -> RawRoute:
    length_m = cumulative_distances(points)[-1]
    return RawRoute(tuple(points), length_m, length_m / 25)


def _bumped(lat: float, *vertices: int) -> list[tuple[float, float]]:
    """Return the road at ``lat`` with a detour of about 1.5 miles at each given vertex."""
    points = _line(lat)
    for vertex in vertices:
        points[vertex] = (lat + 0.022, points[vertex][1])
    return points


def test_a_route_is_a_duplicate_of_itself():
    assert tomtom.is_duplicate(_raw(_line(40.0)), _raw(_line(40.0))) is True


def test_the_same_road_drawn_with_other_points_is_a_duplicate():
    # Positions are compared at shares of each route's own length, not point by point.
    assert tomtom.is_duplicate(_raw(_line(40.0, 3)), _raw(_line(40.0, 41))) is True


def test_a_road_half_a_mile_away_is_a_duplicate():
    assert tomtom.is_duplicate(_raw(_line(40.0)), _raw(_line(40.007))) is True


def test_a_road_35_miles_away_is_not_a_duplicate():
    assert tomtom.is_duplicate(_raw(_line(40.0)), _raw(_line(40.5))) is False


def test_one_of_19_positions_more_than_a_mile_apart_is_still_a_duplicate():
    assert tomtom.is_duplicate(_raw(_line(40.0)), _raw(_bumped(40.0, 10))) is True


def test_two_of_19_positions_more_than_a_mile_apart_is_not_a_duplicate():
    straight, detours = _raw(_line(40.0)), _raw(_bumped(40.0, 6, 14))

    assert tomtom.is_duplicate(straight, detours) is False
    assert tomtom.is_duplicate(detours, straight) is False


def test_a_route_that_covers_half_of_another_is_not_a_duplicate():
    whole = _line(40.0)

    assert tomtom.is_duplicate(_raw(whole), _raw(whole[:11])) is False
