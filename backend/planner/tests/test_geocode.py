"""Place suggestions: TomTom, Photon behind it, and the service that picks."""

import re
import traceback
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests
import responses

from planner.clients import photon, tomtom
from planner.domain.models import Place
from planner.errors import PlannerError
from planner.services import geocode
from planner.tests.fakes import TOMTOM_KEY as KEY
from planner.tests.fakes import load_fixture

pytestmark = pytest.mark.usefixtures("api", "api_key")

PHOTON_URL = "https://photon.komoot.io/api/"
PHOTON_HOST = "photon.komoot.io"
TOMTOM_HOST = "api.tomtom.com"
TOMTOM_SEARCH = re.compile(r"https://api\.tomtom\.com/search/2/search/.+\.json")
CHICAGO = Place("Chicago, Illinois, United States", 41.8756, -87.6244)
DENVER = Place("Denver, CO", 39.7392, -104.9849)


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
    api.add(responses.GET, TOMTOM_SEARCH, json={"results": results})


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


def test_photon_request_asks_for_12_english_results_inside_north_america(api):
    _photon_answers(api, _chicago_feature())

    photon.suggest("chica")

    request = api.calls[0].request
    assert request.method == "GET"
    assert request.url.split("?")[0] == PHOTON_URL
    # Twice as many as are shown: some of what Photon finds is dropped.
    assert _query(request) == {"q": "chica", "limit": "12", "lang": "en", "bbox": "-168,14,-52,72"}
    assert request.headers["User-Agent"] == "truck-routing-demo/1.0"
    assert request.req_kwargs["timeout"] == 3


def test_photon_features_become_labelled_places(api):
    api.add(responses.GET, PHOTON_URL, json=load_fixture("photon_chicago.json"))

    places = photon.suggest("chica")

    # The fixture also holds a repeated label, a feature with nothing to show
    # and a street in London. None of them is suggested.
    # The address does not begin with what was typed, so it follows the two that do.
    assert places == [
        CHICAGO,
        Place("Chicago Heights, Illinois, United States", 41.5061, -87.6356),
        Place("233 South Wacker Drive, Chicago, Illinois, United States", 41.8789, -87.6359),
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


@pytest.mark.parametrize("kind", ["county", "state", "country", "other"])
def test_photon_results_that_are_not_a_place_to_drive_to_are_dropped(api, kind):
    _photon_answers(
        api,
        _feature(name="Dallas", state="Iowa", type=kind),
        _feature(name="Dallas", state="Texas", type="city"),
    )

    places = photon.suggest("dal")

    assert [place.label for place in places] == ["Dallas, Texas"]


@pytest.mark.parametrize("kind", ["city", "district", "locality", "street", "house", None])
def test_photon_keeps_towns_neighbourhoods_and_addresses(api, kind):
    _photon_answers(api, _feature(name="Port of Los Angeles", state="California", type=kind))

    assert len(photon.suggest("port of")) == 1


def test_photon_results_that_begin_with_the_typed_text_come_first(api):
    _photon_answers(
        api,
        _feature(name="West Chicago", state="Illinois"),
        _feature(name="Chico", state="California"),
        _feature(name="North Chicago", state="Illinois"),
        _feature(name="Chicago", state="Illinois"),
    )

    places = photon.suggest("chic")

    # Photon's own order is kept inside each group.
    assert [place.label.split(",")[0] for place in places] == [
        "Chico",
        "Chicago",
        "West Chicago",
        "North Chicago",
    ]


def test_photon_compares_the_typed_text_without_accents_or_case(api):
    _photon_answers(
        api,
        _feature(name="Mont-Tremblant", state="Quebec"),
        _feature(name="Montréal", state="Quebec"),
    )

    places = photon.suggest("montre")

    assert places[0].label == "Montréal, Quebec"


def test_six_suggestions_are_kept_after_what_cannot_be_driven_to_is_dropped(api):
    counties = [_feature(name=f"Dallas {n}", state="Iowa", type="county") for n in range(5)]
    cities = [_feature(name=f"Dallas City {n}", state="Texas", type="city") for n in range(7)]
    _photon_answers(api, *counties, *cities)

    places = photon.suggest("dal")

    assert [place.label for place in places] == [f"Dallas City {n}, Texas" for n in range(6)]


def test_photon_without_matches_is_an_empty_list(api):
    _photon_answers(api)

    assert photon.suggest("zzzzzz") == []


def test_photon_rejecting_the_bounding_box_is_asked_again_without_it(api, caplog):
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
    assert _query(second) == {"q": "paris", "limit": "12", "lang": "en"}
    assert "Photon answered HTTP 400. Asking again without the bounding box." in caplog.text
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


# ---- TomTom search as you type ----


def test_tomtom_search_request_asks_for_places_and_addresses_as_typed(api):
    _tomtom_answers(api, DENVER)

    tomtom.suggest("Denver, CO")

    request = api.calls[0].request
    assert request.method == "GET"
    # The query is part of the path, so its comma and space are percent-encoded.
    assert request.url.split("?")[0] == "https://api.tomtom.com/search/2/search/Denver%2C%20CO.json"
    assert _query(request) == {
        "key": KEY,
        # The text may be half a word.
        "typeahead": "true",
        "limit": "10",
        "countrySet": "US,CA,MX",
        # Places, addresses and streets: no shops or sights.
        "idxSet": "Geo,PAD,Addr,Str",
    }
    assert request.req_kwargs["timeout"] == 3


def test_tomtom_results_become_places(api):
    api.add(responses.GET, TOMTOM_SEARCH, json=load_fixture("tomtom_geocode.json"))

    places = tomtom.suggest("denver, co")

    # The fixture's third result has no address text and its fourth no position.
    assert places == [DENVER, Place("Denver, NC", 35.5313, -81.0298)]


def _result(label: str, **extra) -> dict:
    address = {"freeformAddress": label, **extra.pop("address", {})}
    return {"address": address, "position": {"lat": 40.0, "lon": -90.0}, **extra}


def test_a_tomtom_label_ends_with_the_country_when_tomtom_names_it(api):
    api.add(
        responses.GET,
        TOMTOM_SEARCH,
        json={
            "results": [
                _result("Chicago, IL", address={"country": "United States"}),
                _result("Chicoutimi QC", address={"country": "Canada"}),
                # Already there: not said twice.
                _result("Tijuana, Baja California, Mexico", address={"country": "Mexico"}),
            ]
        },
    )

    assert [place.label for place in tomtom.suggest("chi")] == [
        "Chicago, IL, United States",
        "Chicoutimi QC, Canada",
        "Tijuana, Baja California, Mexico",
    ]


@pytest.mark.parametrize(
    "area",
    ["Country", "CountrySubdivision", "CountrySecondarySubdivision", "CountryTertiarySubdivision"],
)
def test_tomtom_areas_that_are_not_a_place_to_drive_to_are_dropped(api, area):
    api.add(
        responses.GET,
        TOMTOM_SEARCH,
        json={
            "results": [
                _result("Dallas County, IA", entityType=area),
                _result("Dallas, TX", entityType="Municipality"),
                _result("100 Main Street, Dallas, TX 75202"),
            ]
        },
    )

    assert [place.label for place in tomtom.suggest("dal")] == [
        "Dallas, TX",
        "100 Main Street, Dallas, TX 75202",
    ]


def test_tomtom_keeps_at_most_6_distinct_places(api):
    many = [Place(f"Springfield {number}", 40.0 + number, -90.0) for number in range(8)]
    _tomtom_answers(api, many[0], *many)

    assert tomtom.suggest("springfield") == many[:6]


def test_tomtom_without_matches_is_an_empty_list(api):
    _tomtom_answers(api)

    assert tomtom.suggest("zzzzzz") == []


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
def test_tomtom_search_failure_is_geocoding_unavailable(api, answer):
    api.add(responses.GET, TOMTOM_SEARCH, **answer)

    with pytest.raises(PlannerError) as raised:
        tomtom.suggest("denver")

    assert raised.value.code == "geocoding_unavailable"


def test_tomtom_search_error_does_not_carry_the_key(api):
    leaky = f"Max retries exceeded with url: /search/2/search/denver.json?key={KEY}"
    api.add(responses.GET, TOMTOM_SEARCH, body=requests.ConnectionError(leaky))

    with pytest.raises(PlannerError) as raised:
        tomtom.suggest("denver")

    assert raised.value.__cause__ is None
    assert KEY not in str(raised.value)
    assert KEY not in "".join(traceback.format_exception(raised.value))


def test_tomtom_search_without_a_key_makes_no_http_call(api, monkeypatch):
    monkeypatch.delenv("TOMTOM_API_KEY")

    with pytest.raises(PlannerError) as raised:
        tomtom.suggest("denver")

    assert raised.value.code == "geocoding_unavailable"
    assert len(api.calls) == 0


# ---- which provider answers ----


def test_tomtom_with_results_answers_and_photon_is_not_called(api):
    _tomtom_answers(api, DENVER)

    source, places = geocode.suggest("denv")

    assert source == "tomtom"
    assert places == [DENVER]
    assert len(_calls(api, TOMTOM_HOST)) == 1
    assert _calls(api, PHOTON_HOST) == []


@pytest.mark.parametrize("tomtom_outcome", ["nothing", "error", "timeout"])
@pytest.mark.parametrize("photon_features", [[_chicago_feature()], []], ids=["found", "empty"])
def test_photon_answers_when_tomtom_has_nothing_or_fails(api, tomtom_outcome, photon_features):
    if tomtom_outcome == "nothing":
        _tomtom_answers(api)
    else:
        _fails(api, TOMTOM_SEARCH, tomtom_outcome)
    _photon_answers(api, *photon_features)

    source, places = geocode.suggest("chica")

    assert source == "photon"
    assert places == ([CHICAGO] if photon_features else [])
    assert len(_calls(api, PHOTON_HOST)) == 1


@pytest.mark.parametrize("photon_outcome", ["error", "timeout"])
def test_tomtom_with_nothing_and_photon_failing_is_an_empty_tomtom_answer(api, photon_outcome):
    _tomtom_answers(api)
    _fails(api, PHOTON_URL, photon_outcome)

    assert geocode.suggest("zzzzzz") == ("tomtom", [])


@pytest.mark.parametrize("photon_outcome", ["error", "timeout"])
@pytest.mark.parametrize("tomtom_outcome", ["error", "timeout"])
def test_both_providers_failing_is_geocoding_unavailable(api, photon_outcome, tomtom_outcome):
    _fails(api, PHOTON_URL, photon_outcome)
    _fails(api, TOMTOM_SEARCH, tomtom_outcome)

    with pytest.raises(PlannerError) as raised:
        geocode.suggest("chica")

    assert raised.value.code == "geocoding_unavailable"
    assert len(_calls(api, PHOTON_HOST)) == 1
    assert len(_calls(api, TOMTOM_HOST)) == 1


def test_a_missing_tomtom_key_leaves_the_search_to_photon(api, monkeypatch):
    monkeypatch.delenv("TOMTOM_API_KEY")
    _photon_answers(api, _chicago_feature())

    assert geocode.suggest("chica") == ("photon", [CHICAGO])
    assert _calls(api, TOMTOM_HOST) == []


def test_providers_are_asked_for_the_trimmed_lower_cased_query(api):
    _tomtom_answers(api)
    _photon_answers(api, _chicago_feature())

    geocode.suggest("  Denver, CO ")

    assert "/search/denver%2C%20co.json" in _calls(api, TOMTOM_HOST)[0].request.url
    assert _query(_calls(api, PHOTON_HOST)[0].request)["q"] == "denver, co"


# ---- cache ----


def test_a_repeated_query_makes_no_second_http_call(api):
    _tomtom_answers(api, DENVER)

    first = geocode.suggest("denv")
    second = geocode.suggest("denv")

    assert second == first
    assert len(api.calls) == 1


def test_queries_that_differ_only_in_case_and_spaces_share_the_cache(api):
    _tomtom_answers(api, DENVER)

    first = geocode.suggest("Denv")
    second = geocode.suggest("  dENV ")

    assert second == first
    assert len(api.calls) == 1


def test_a_photon_answer_is_cached_too(api):
    _tomtom_answers(api)
    _photon_answers(api, _chicago_feature())

    geocode.suggest("chica")
    assert geocode.suggest("chica") == ("photon", [CHICAGO])

    assert len(api.calls) == 2


def test_a_different_query_is_asked_again(api):
    _tomtom_answers(api, DENVER)

    geocode.suggest("denv")
    geocode.suggest("denve")

    assert len(_calls(api, TOMTOM_HOST)) == 2


def test_an_error_is_not_cached(api):
    # First both providers fail; then TomTom is back.
    api.add(responses.GET, TOMTOM_SEARCH, status=500)
    api.add(responses.GET, PHOTON_URL, status=500)
    _tomtom_answers(api, DENVER)
    with pytest.raises(PlannerError):
        geocode.suggest("denv")

    source, places = geocode.suggest("denv")

    assert (source, places) == ("tomtom", [DENVER])
    assert len(_calls(api, TOMTOM_HOST)) == 2


def test_an_empty_answer_given_while_photon_was_failing_is_not_cached(api):
    _tomtom_answers(api)
    api.add(responses.GET, PHOTON_URL, status=500)
    _tomtom_answers(api)
    _photon_answers(api, _chicago_feature())
    assert geocode.suggest("chica") == ("tomtom", [])

    assert geocode.suggest("chica") == ("photon", [CHICAGO])


def test_an_empty_answer_given_while_tomtom_was_failing_is_not_cached(api):
    # First TomTom fails and Photon finds nothing; then TomTom is back.
    api.add(responses.GET, TOMTOM_SEARCH, status=500)
    _photon_answers(api)
    _tomtom_answers(api, DENVER)
    assert geocode.suggest("denv") == ("photon", [])

    assert geocode.suggest("denv") == ("tomtom", [DENVER])


def test_places_photon_found_while_tomtom_was_failing_are_cached(api):
    api.add(responses.GET, TOMTOM_SEARCH, status=500)
    _photon_answers(api, _chicago_feature())

    geocode.suggest("chica")
    assert geocode.suggest("chica") == ("photon", [CHICAGO])

    assert len(api.calls) == 2
