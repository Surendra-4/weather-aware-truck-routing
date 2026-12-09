"""Place suggestions: Photon, the TomTom fallback and the service that picks (PLAN.md M3.2)."""

import json
import re
import traceback
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
import responses

from planner.clients import photon, tomtom
from planner.domain.models import Place
from planner.errors import PlannerError
from planner.services import geocode

KEY = "tt-test-key-0123456789abcdef"
PHOTON_URL = "https://photon.komoot.io/api/"
PHOTON_HOST = "photon.komoot.io"
TOMTOM_HOST = "api.tomtom.com"
TOMTOM_GEOCODE = re.compile(r"https://api\.tomtom\.com/search/2/geocode/.+\.json")
FIXTURES = Path(__file__).parent / "fixtures"
CHICAGO = Place("Chicago, Illinois, United States", 41.8756, -87.6244)
DENVER = Place("Denver, CO", 39.7392, -104.9849)


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    """Give the TomTom client a key that is not the real one from ``.env``."""
    monkeypatch.setenv("TOMTOM_API_KEY", KEY)


@pytest.fixture(autouse=True)
def api():
    """Mock every HTTP call. A request nothing was registered for cannot reach a provider."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _feature(lon: float = -87.6244, lat: float = 41.8756, **properties) -> dict:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": properties,
    }


def _chicago_feature() -> dict:
    return _feature(name="Chicago", state="Illinois", country="United States", countrycode="US")


def _photon_answers(api, *features: dict) -> None:
    api.add(
        responses.GET, PHOTON_URL, json={"type": "FeatureCollection", "features": list(features)}
    )


def _tomtom_answers(api, *places: Place) -> None:
    results = [
        {
            "address": {"freeformAddress": place.label, "countryCode": "US"},
            "position": {"lat": place.lat, "lon": place.lon},
        }
        for place in places
    ]
    api.add(responses.GET, TOMTOM_GEOCODE, json={"results": results})


def _fails(api, url, how: str) -> None:
    """Make a provider answer with a server error or not answer at all."""
    if how == "error":
        api.add(responses.GET, url, status=500)
    else:
        api.add(responses.GET, url, body=requests.Timeout("timed out"))


def _calls(api, host: str) -> list:
    return [call for call in api.calls if urlsplit(call.request.url).netloc == host]


def _query(request) -> dict[str, str]:
    return dict(parse_qsl(urlsplit(request.url).query))


# ---- Photon ----


def test_photon_request_matches_the_plan(api):
    _photon_answers(api, _chicago_feature())

    photon.suggest("chica")

    request = api.calls[0].request
    assert request.method == "GET"
    assert request.url.split("?")[0] == PHOTON_URL
    assert _query(request) == {"q": "chica", "limit": "6", "lang": "en", "bbox": "-168,14,-52,72"}
    assert request.headers["User-Agent"] == "truck-routing-demo/1.0"
    assert request.req_kwargs["timeout"] == 3


def test_photon_features_become_labelled_places(api):
    api.add(responses.GET, PHOTON_URL, json=_fixture("photon_chicago.json"))

    places = photon.suggest("chica")

    # The fixture also holds a repeated label, a feature with nothing to show
    # and a street in London. None of them is suggested.
    assert places == [
        CHICAGO,
        Place("233 South Wacker Drive, Chicago, Illinois, United States", 41.8789, -87.6359),
        Place("Chicago Heights, Illinois, United States", 41.5061, -87.6356),
    ]


@pytest.mark.parametrize(
    ("properties", "label"),
    [
        pytest.param(
            {
                "name": "Willis Tower",
                "city": "Chicago",
                "state": "Illinois",
                "country": "United States",
            },
            "Willis Tower, Chicago, Illinois, United States",
            id="name, city, state, country",
        ),
        pytest.param(
            {"housenumber": "233", "street": "South Wacker Drive", "city": "Chicago"},
            "233 South Wacker Drive, Chicago",
            id="no name: house number and street",
        ),
        pytest.param(
            {"street": "South Wacker Drive", "city": "Chicago", "state": "Illinois"},
            "South Wacker Drive, Chicago, Illinois",
            id="no name: street alone",
        ),
        pytest.param(
            {"name": "Denver", "city": "Denver", "state": "Colorado", "country": "United States"},
            "Denver, Colorado, United States",
            id="repeated value shown once",
        ),
        pytest.param(
            {"name": "Denver", "city": "", "state": "  ", "country": "United States"},
            "Denver, United States",
            id="empty values left out",
        ),
        pytest.param({"name": "Springfield"}, "Springfield", id="name alone"),
        pytest.param(
            {"name": "Toronto", "state": "Ontario", "country": "Canada", "countrycode": "CA"},
            "Toronto, Ontario, Canada",
            id="Canada",
        ),
    ],
)
def test_photon_label_rule(api, properties, label):
    _photon_answers(api, _feature(**properties))

    assert [place.label for place in photon.suggest("query")] == [label]


def test_photon_coordinates_are_longitude_then_latitude(api):
    _photon_answers(api, _feature(lon=-104.9849, lat=39.7392, name="Denver"))

    (place,) = photon.suggest("denver")

    assert (place.lat, place.lon) == (39.7392, -104.9849)


def test_photon_keeps_at_most_6_suggestions(api):
    _photon_answers(api, *[_feature(name=f"Springfield {number}") for number in range(8)])

    places = photon.suggest("springfield")

    assert [place.label for place in places] == [f"Springfield {number}" for number in range(6)]


def test_photon_without_matches_is_an_empty_list(api):
    _photon_answers(api)

    assert photon.suggest("zzzzzz") == []


def test_photon_rejecting_the_bounding_box_is_asked_again_without_it(api):
    api.add(responses.GET, PHOTON_URL, status=400, json={"message": "bbox is not valid"})
    _photon_answers(
        api,
        _feature(name="Paris", country="France", countrycode="FR"),
        _feature(name="Paris", state="Texas", country="United States", countrycode="US"),
        _feature(name="Paris", state="Ontario", country="Canada", countrycode="CA"),
        _feature(name="Paris", state="Durango", country="Mexico", countrycode="MX"),
    )

    places = photon.suggest("paris")

    first, second = (call.request for call in api.calls)
    assert "bbox" in _query(first)
    assert _query(second) == {"q": "paris", "limit": "6", "lang": "en"}
    # Without the box, results are kept by country instead.
    assert [place.label for place in places] == [
        "Paris, Texas, United States",
        "Paris, Ontario, Canada",
        "Paris, Durango, Mexico",
    ]


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({"status": 500}, id="server error"),
        pytest.param({"status": 429}, id="rate limited"),
        pytest.param({"body": requests.Timeout("timed out")}, id="timeout"),
        pytest.param({"body": requests.ConnectionError("refused")}, id="connection error"),
        pytest.param({"body": "<html>not json</html>"}, id="not JSON"),
        pytest.param({"json": ["not", "an", "object"]}, id="unexpected JSON"),
    ],
)
def test_photon_failure_is_geocoding_unavailable(api, answer):
    api.add(responses.GET, PHOTON_URL, **answer)

    with pytest.raises(PlannerError) as raised:
        photon.suggest("chica")

    assert raised.value.code == "geocoding_unavailable"


# ---- TomTom geocoding ----


def test_tomtom_geocode_request_matches_the_plan(api):
    _tomtom_answers(api, DENVER)

    tomtom.geocode("Denver, CO")

    request = api.calls[0].request
    assert request.method == "GET"
    # The query is part of the path, so its comma and space are percent-encoded.
    assert request.url.split("?")[0] == (
        "https://api.tomtom.com/search/2/geocode/Denver%2C%20CO.json"
    )
    # No "typeahead": TomTom rejects it on the free geocoding API.
    assert _query(request) == {"key": KEY, "limit": "5", "countrySet": "US,CA,MX"}
    assert request.req_kwargs["timeout"] == 5


def test_tomtom_geocode_results_become_places(api):
    api.add(responses.GET, TOMTOM_GEOCODE, json=_fixture("tomtom_geocode.json"))

    places = tomtom.geocode("denver, co")

    # The fixture's third result has no address text and its fourth no position.
    assert places == [DENVER, Place("Denver, NC", 35.5313, -81.0298)]


def test_tomtom_geocode_without_matches_is_an_empty_list(api):
    _tomtom_answers(api)

    assert tomtom.geocode("zzzzzz") == []


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param({"status": 403}, id="forbidden"),
        pytest.param({"status": 429}, id="rate limited"),
        pytest.param({"status": 500}, id="server error"),
        pytest.param({"body": requests.Timeout("timed out")}, id="timeout"),
        pytest.param({"body": "not json"}, id="not JSON"),
    ],
)
def test_tomtom_geocode_failure_is_geocoding_unavailable(api, answer):
    api.add(responses.GET, TOMTOM_GEOCODE, **answer)

    with pytest.raises(PlannerError) as raised:
        tomtom.geocode("denver")

    assert raised.value.code == "geocoding_unavailable"


def test_tomtom_geocode_error_does_not_carry_the_key(api):
    leaky = f"Max retries exceeded with url: /search/2/geocode/denver.json?key={KEY}"
    api.add(responses.GET, TOMTOM_GEOCODE, body=requests.ConnectionError(leaky))

    with pytest.raises(PlannerError) as raised:
        tomtom.geocode("denver")

    assert raised.value.__cause__ is None
    assert KEY not in str(raised.value)
    assert KEY not in "".join(traceback.format_exception(raised.value))


def test_tomtom_geocode_without_a_key_makes_no_http_call(api, monkeypatch):
    monkeypatch.delenv("TOMTOM_API_KEY")

    with pytest.raises(PlannerError) as raised:
        tomtom.geocode("denver")

    assert raised.value.code == "geocoding_unavailable"
    assert len(api.calls) == 0


# ---- which provider answers (the table in PLAN.md 9.2) ----


def test_photon_with_results_answers_and_tomtom_is_not_called(api):
    _photon_answers(api, _chicago_feature())

    source, places = geocode.suggest("chica")

    assert source == "photon"
    assert places == [CHICAGO]
    assert len(_calls(api, PHOTON_HOST)) == 1
    assert _calls(api, TOMTOM_HOST) == []


@pytest.mark.parametrize("photon_outcome", ["nothing", "error", "timeout"])
@pytest.mark.parametrize("tomtom_places", [[DENVER], []], ids=["tomtom results", "tomtom empty"])
def test_tomtom_answers_when_photon_has_nothing_or_fails(api, photon_outcome, tomtom_places):
    if photon_outcome == "nothing":
        _photon_answers(api)
    else:
        _fails(api, PHOTON_URL, photon_outcome)
    _tomtom_answers(api, *tomtom_places)

    source, places = geocode.suggest("denver")

    assert source == "tomtom"
    assert places == tomtom_places
    assert len(_calls(api, TOMTOM_HOST)) == 1


@pytest.mark.parametrize("tomtom_outcome", ["error", "timeout"])
def test_photon_with_nothing_and_tomtom_failing_is_an_empty_photon_answer(api, tomtom_outcome):
    _photon_answers(api)
    _fails(api, TOMTOM_GEOCODE, tomtom_outcome)

    assert geocode.suggest("zzzzzz") == ("photon", [])


@pytest.mark.parametrize("photon_outcome", ["error", "timeout"])
@pytest.mark.parametrize("tomtom_outcome", ["error", "timeout"])
def test_both_providers_failing_is_geocoding_unavailable(api, photon_outcome, tomtom_outcome):
    _fails(api, PHOTON_URL, photon_outcome)
    _fails(api, TOMTOM_GEOCODE, tomtom_outcome)

    with pytest.raises(PlannerError) as raised:
        geocode.suggest("chica")

    assert raised.value.code == "geocoding_unavailable"
    assert len(_calls(api, PHOTON_HOST)) == 1
    assert len(_calls(api, TOMTOM_HOST)) == 1


def test_missing_tomtom_key_still_lets_photon_answer_an_empty_list(api, monkeypatch):
    monkeypatch.delenv("TOMTOM_API_KEY")
    _photon_answers(api)

    assert geocode.suggest("zzzzzz") == ("photon", [])
    assert _calls(api, TOMTOM_HOST) == []


def test_tomtom_suggestions_are_capped_at_6(api):
    _photon_answers(api)
    many = [Place(f"Springfield {number}", 40.0 + number, -90.0) for number in range(8)]
    _tomtom_answers(api, *many)

    source, places = geocode.suggest("springfield")

    assert source == "tomtom"
    assert places == many[:6]


def test_providers_are_asked_for_the_trimmed_lower_cased_query(api):
    _photon_answers(api)
    _tomtom_answers(api, DENVER)

    geocode.suggest("  Denver, CO ")

    assert _query(_calls(api, PHOTON_HOST)[0].request)["q"] == "denver, co"
    assert "/geocode/denver%2C%20co.json" in _calls(api, TOMTOM_HOST)[0].request.url


# ---- cache ----


def test_a_repeated_query_makes_no_second_http_call(api):
    _photon_answers(api, _chicago_feature())

    first = geocode.suggest("chica")
    second = geocode.suggest("chica")

    assert second == first
    assert len(api.calls) == 1


def test_queries_that_differ_only_in_case_and_spaces_share_the_cache(api):
    _photon_answers(api, _chicago_feature())

    first = geocode.suggest("Chica")
    second = geocode.suggest("  chICA ")

    assert second == first
    assert len(api.calls) == 1


def test_a_tomtom_answer_is_cached_too(api):
    _photon_answers(api)
    _tomtom_answers(api, DENVER)

    geocode.suggest("denver")
    assert geocode.suggest("denver") == ("tomtom", [DENVER])

    assert len(api.calls) == 2


def test_a_different_query_is_asked_again(api):
    _photon_answers(api, _chicago_feature())

    geocode.suggest("chica")
    geocode.suggest("chicag")

    assert len(_calls(api, PHOTON_HOST)) == 2


def test_an_error_is_not_cached(api):
    # First both providers fail; then Photon is back.
    api.add(responses.GET, PHOTON_URL, status=500)
    api.add(responses.GET, TOMTOM_GEOCODE, status=500)
    _photon_answers(api, _chicago_feature())
    with pytest.raises(PlannerError):
        geocode.suggest("chica")

    source, places = geocode.suggest("chica")

    assert (source, places) == ("photon", [CHICAGO])
    assert len(_calls(api, PHOTON_HOST)) == 2


def test_an_empty_answer_given_while_tomtom_was_failing_is_not_cached(api):
    _photon_answers(api)
    api.add(responses.GET, TOMTOM_GEOCODE, status=500)
    _tomtom_answers(api, DENVER)
    assert geocode.suggest("denver") == ("photon", [])

    assert geocode.suggest("denver") == ("tomtom", [DENVER])
