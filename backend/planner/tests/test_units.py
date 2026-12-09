"""Units, constants, risk levels, forecast series and errors (PLAN.md M2.1)."""

from datetime import UTC, datetime, timedelta

import pytest

from planner.domain import constants
from planner.domain.models import HourlySeries, RiskLevel, Sampling, WeatherSample
from planner.domain.units import lb_to_kg, meters_to_miles, miles_to_meters
from planner.errors import MESSAGES, PlannerError, RouteTooLongError

HOUR = datetime(2026, 12, 8, 20, tzinfo=UTC)


def _series(*, wind, gust, rain, snow, showers=()) -> HourlySeries:
    """Return a forecast with one value per hour, starting at ``HOUR``."""
    times = tuple(HOUR + timedelta(hours=index) for index in range(len(wind)))
    return HourlySeries(times, tuple(wind), tuple(gust), tuple(rain), tuple(snow), tuple(showers))


# ---- units ----


def test_42000_lb_is_19051_kg():
    assert round(lb_to_kg(42_000)) == 19_051


def test_one_pound_is_the_exact_international_pound():
    assert lb_to_kg(1) == 0.45359237


def test_1609_344_metres_is_one_mile():
    assert meters_to_miles(1_609.344) == 1.0


def test_miles_and_metres_convert_both_ways():
    assert miles_to_meters(1) == 1_609.344
    assert meters_to_miles(miles_to_meters(1_003.4)) == pytest.approx(1_003.4)


# ---- constants the brief and the plan fix ----


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("METERS_PER_MILE", 1_609.344),
        ("KG_PER_LB", 0.45359237),
        ("TRUCK_TARE_LB", 35_000),
        ("MAX_GROSS_LB", 80_000),
        ("MAX_LOAD_LB", 80_000),
        ("ALLOWED_INTERVALS_MI", (10, 25, 50)),
        ("MAX_TRIP_HOURS", 96),
        ("MAX_DEPART_AHEAD_DAYS", 10),
        ("DEPART_PAST_GRACE_MIN", 60),
        ("AVG_RISK_TIE_TOLERANCE", 0.05),
        ("HEATMAP_HOURS", 48),
        ("HEATMAP_BUFFER_MI", 30),
        ("ROUTE_MAX_POINTS", 3_000),
        ("WEATHER_CHUNK", 300),
        ("WEATHER_CACHE_TTL_S", 1_800),
        ("ROUTE_CACHE_TTL_S", 600),
        ("SUGGEST_CACHE_TTL_S", 600),
        # These three differ from PLAN.md on purpose: one budget for the whole plan.
        ("MAX_INTERVALS_PER_PLAN", 360),
        ("HEATMAP_MIN_CELLS", 150),
        ("HEATMAP_MAX_CELLS", 400),
    ],
)
def test_constant_has_the_agreed_value(name, value):
    assert getattr(constants, name) == value


# ---- risk levels ----


def test_risk_levels_are_ordered_from_low_to_no_travel():
    assert (
        RiskLevel.LOW < RiskLevel.MODERATE < RiskLevel.HIGH < RiskLevel.SEVERE < RiskLevel.NO_TRAVEL
    )
    assert max(RiskLevel.HIGH, RiskLevel.LOW, RiskLevel.SEVERE) is RiskLevel.SEVERE


@pytest.mark.parametrize(
    ("level", "score", "identifier"),
    [
        (RiskLevel.LOW, 0, "low"),
        (RiskLevel.MODERATE, 1, "moderate"),
        (RiskLevel.HIGH, 2, "high"),
        (RiskLevel.SEVERE, 3, "severe"),
        (RiskLevel.NO_TRAVEL, 4, "no_travel"),
    ],
)
def test_risk_level_has_its_score_and_api_identifier(level, score, identifier):
    assert level.score == score
    assert level.value == identifier


def test_there_are_exactly_five_risk_levels():
    assert [level.value for level in RiskLevel] == [
        "low",
        "moderate",
        "high",
        "severe",
        "no_travel",
    ]


# ---- weather at an hour (PLAN.md 6.5) ----


def test_sample_at_reads_the_values_stamped_with_that_hour():
    series = _series(wind=[10.0, 20.0], gust=[15.0, 30.0], rain=[0.0, 0.2], snow=[0.0, 1.5])

    sample = series.sample_at(HOUR + timedelta(hours=1))

    assert sample == WeatherSample(wind_mph=20.0, gust_mph=30.0, rain_in_hr=0.2, snow_in_hr=1.5)


@pytest.mark.parametrize(
    ("rain", "showers", "expected"),
    [
        (0.07, 0.03, 0.1),  # exactly on the Moderate threshold once added
        (0.1, 0.2, 0.3),  # 0.30000000000000004 as a raw float sum
        (0.25, 0.0, 0.25),
        (0.0, 0.5, 0.5),
    ],
)
def test_rain_is_rain_plus_showers_without_float_noise(rain, showers, expected):
    series = _series(wind=[5.0], gust=[5.0], rain=[rain], snow=[0.0], showers=[showers])

    assert series.sample_at(HOUR).rain_in_hr == expected


def test_series_without_showers_uses_rain_alone():
    series = _series(wind=[5.0], gust=[5.0], rain=[0.12], snow=[0.0])

    assert series.sample_at(HOUR).rain_in_hr == 0.12


def test_missing_rain_showers_and_snow_count_as_zero():
    series = _series(wind=[5.0], gust=[6.0], rain=[None], snow=[None], showers=[None])

    sample = series.sample_at(HOUR)

    assert (sample.rain_in_hr, sample.snow_in_hr) == (0.0, 0.0)


def test_missing_gust_uses_the_sustained_wind():
    series = _series(wind=[14.2], gust=[None], rain=[0.0], snow=[0.0])

    sample = series.sample_at(HOUR)

    assert (sample.wind_mph, sample.gust_mph) == (14.2, 14.2)


def test_missing_sustained_wind_uses_the_gust():
    series = _series(wind=[None], gust=[31.0], rain=[0.0], snow=[0.0])

    sample = series.sample_at(HOUR)

    assert (sample.wind_mph, sample.gust_mph) == (31.0, 31.0)


def test_both_wind_values_missing_is_weather_unavailable():
    series = _series(wind=[None], gust=[None], rain=[0.0], snow=[0.0])

    with pytest.raises(PlannerError) as raised:
        series.sample_at(HOUR)

    assert raised.value.code == "weather_unavailable"


def test_hour_not_in_the_series_is_weather_unavailable():
    series = _series(wind=[5.0], gust=[5.0], rain=[0.0], snow=[0.0])

    with pytest.raises(PlannerError) as raised:
        series.sample_at(HOUR + timedelta(hours=1))

    assert raised.value.code == "weather_unavailable"


def test_half_past_is_not_matched_to_a_neighbouring_hour():
    series = _series(wind=[5.0, 6.0], gust=[5.0, 6.0], rain=[0.0, 0.0], snow=[0.0, 0.0])

    with pytest.raises(PlannerError):
        series.sample_at(HOUR + timedelta(minutes=30))


def test_series_cut_short_is_weather_unavailable():
    times = (HOUR, HOUR + timedelta(hours=1))
    series = HourlySeries(times, (5.0,), (5.0,), (0.0,), (0.0,))

    with pytest.raises(PlannerError) as raised:
        series.sample_at(HOUR + timedelta(hours=1))

    assert raised.value.code == "weather_unavailable"


def test_raw_at_leaves_missing_wind_as_none_for_the_heatmap():
    series = _series(wind=[None], gust=[None], rain=[None], snow=[0.5], showers=[0.02])

    assert series.raw_at(HOUR) == (None, None, 0.02, 0.5)


# ---- sampling ----


def test_sampling_is_adjusted_only_when_the_interval_changed():
    assert Sampling(10, 25, 4_500.0).adjusted is True
    assert Sampling(25, 25, 4_500.0).adjusted is False


# ---- errors ----


def test_planner_error_takes_its_message_from_the_code():
    error = PlannerError("no_route_found")

    assert error.code == "no_route_found"
    assert error.message == MESSAGES["no_route_found"]
    assert str(error) == MESSAGES["no_route_found"]
    assert error.retry_after_s is None
    assert error.details == {}


def test_planner_error_keeps_retry_after_and_details():
    error = PlannerError("weather_rate_limited", retry_after_s=40, details={"field": "why"})

    assert error.retry_after_s == 40
    assert error.details == {"field": "why"}


def test_planner_error_with_an_unknown_code_gets_the_generic_message():
    assert PlannerError("something_new").message == MESSAGES["internal_error"]


def test_route_too_long_error_has_its_code_and_message():
    error = RouteTooLongError()

    assert isinstance(error, PlannerError)
    assert error.code == "route_too_long"
    assert error.message == MESSAGES["route_too_long"]
