"""Risk classification: the brief's threshold table and load rules (PLAN.md M2.3)."""

import pytest

from planner.domain import risk
from planner.domain.models import RiskLevel
from planner.domain.risk import classify_weather

# Value -> expected level, with every other factor at 0 and no load.
WIND_CASES = [
    (0, "low"),
    (24.9, "low"),
    (25, "moderate"),
    (34.9, "moderate"),
    (35, "high"),
    (44.9, "high"),
    (45, "severe"),
    (54.9, "severe"),
    (55, "no_travel"),
    (90, "no_travel"),
]
RAIN_CASES = [
    (0, "low"),
    (0.099, "low"),
    (0.10, "moderate"),
    (0.249, "moderate"),
    (0.25, "high"),
    (0.499, "high"),
    (0.50, "severe"),
    (1.00, "severe"),
    (1.001, "no_travel"),
]
SNOW_CASES = [
    (0, "low"),
    (0.49, "low"),
    (0.5, "moderate"),
    (0.99, "moderate"),
    (1.0, "high"),
    (1.99, "high"),
    (2.0, "severe"),
    (3.0, "severe"),
    (3.01, "no_travel"),
]


@pytest.mark.parametrize(("wind", "expected"), WIND_CASES)
def test_wind_thresholds(wind, expected):
    result = classify_weather(wind, 0, 0, 0, 0)

    assert result.level.value == expected
    assert result.wind_level.value == expected
    assert result.rain_level is RiskLevel.LOW
    assert result.snow_level is RiskLevel.LOW
    assert result.load_rule is None


@pytest.mark.parametrize(("rain", "expected"), RAIN_CASES)
def test_rain_thresholds(rain, expected):
    result = classify_weather(0, 0, rain, 0, 0)

    assert result.level.value == expected
    assert result.rain_level.value == expected
    assert result.wind_level is RiskLevel.LOW
    assert result.snow_level is RiskLevel.LOW
    assert result.load_rule is None


@pytest.mark.parametrize(("snow", "expected"), SNOW_CASES)
def test_snow_thresholds(snow, expected):
    result = classify_weather(0, 0, 0, snow, 0)

    assert result.level.value == expected
    assert result.snow_level.value == expected
    assert result.wind_level is RiskLevel.LOW
    assert result.rain_level is RiskLevel.LOW
    assert result.load_rule is None


@pytest.mark.parametrize(
    ("wind", "load_lb", "expected", "load_rule"),
    [
        # L1: 55 mph or more is No Travel for any load. No load rule is recorded,
        # because the wind table alone already says so.
        pytest.param(55, 0, "no_travel", None, id="L1 wind 55 empty"),
        pytest.param(55, 80_000, "no_travel", None, id="L1 wind 55 full"),
        pytest.param(70, 30_001, "no_travel", None, id="L1 wind 70"),
        # L2: 45-54 mph with more than 30,000 lb is No Travel.
        pytest.param(45, 30_000, "severe", None, id="L2 wind 45 at 30,000"),
        pytest.param(54.9, 30_000, "severe", None, id="L2 wind 54.9 at 30,000"),
        pytest.param(45, 30_001, "no_travel", "L2", id="L2 wind 45 at 30,001"),
        pytest.param(54.9, 30_001, "no_travel", "L2", id="L2 wind 54.9 at 30,001"),
        pytest.param(50, 80_000, "no_travel", "L2", id="L2 wind 50 full"),
        # L3: 35-44 mph with more than 40,000 lb is Severe.
        pytest.param(35, 40_000, "high", None, id="L3 wind 35 at 40,000"),
        pytest.param(44.9, 40_000, "high", None, id="L3 wind 44.9 at 40,000"),
        pytest.param(35, 40_001, "severe", "L3", id="L3 wind 35 at 40,001"),
        pytest.param(44.9, 40_001, "severe", "L3", id="L3 wind 44.9 at 40,001"),
        pytest.param(40, 80_000, "severe", "L3", id="L3 wind 40 full"),
        # Rules that do not apply.
        pytest.param(34.9, 80_000, "moderate", None, id="34.9 mph is below L3"),
        pytest.param(44.9, 35_000, "high", None, id="35,000 lb is below the L3 load"),
        pytest.param(44.9, 30_001, "high", None, id="L2 load but L3 wind"),
        pytest.param(10, 80_000, "low", None, id="calm with a full load"),
    ],
)
def test_load_rules(wind, load_lb, expected, load_rule):
    result = classify_weather(wind, 0, 0, 0, load_lb)

    assert result.level.value == expected
    # The recorded wind level is the one after the load rules.
    assert result.wind_level.value == expected
    assert result.load_rule == load_rule


@pytest.mark.parametrize(
    ("wind", "gust", "load_lb", "expected", "load_rule"),
    [
        pytest.param(10, 46, 0, "severe", None, id="gust sets the level"),
        pytest.param(30, 20, 0, "moderate", None, id="sustained wind sets the level"),
        pytest.param(24.9, 25, 0, "moderate", None, id="gust on the threshold"),
        pytest.param(10, 46, 30_001, "no_travel", "L2", id="gust triggers L2"),
        pytest.param(10, 36, 40_001, "severe", "L3", id="gust triggers L3"),
        pytest.param(54, 55, 0, "no_travel", None, id="gust triggers L1"),
    ],
)
def test_wind_is_the_higher_of_sustained_wind_and_gust(wind, gust, load_lb, expected, load_rule):
    result = classify_weather(wind, gust, 0, 0, load_lb)

    assert result.level.value == expected
    assert result.wind_level.value == expected
    assert result.load_rule == load_rule


@pytest.mark.parametrize(
    ("weather", "levels", "expected"),
    [
        pytest.param(
            (10, 0.3, 0.6),
            ("low", "high", "moderate"),
            "high",
            id="wind low, rain high, snow moderate",
        ),
        pytest.param(
            (50, 0.0, 0.0), ("severe", "low", "low"), "severe", id="wind severe, rain low"
        ),
        pytest.param(
            (0, 0.0, 3.5), ("low", "low", "no_travel"), "no_travel", id="snow no travel, others low"
        ),
        pytest.param((10, 0.05, 0.2), ("low", "low", "low"), "low", id="all low"),
        pytest.param(
            (30, 0.6, 1.5), ("moderate", "severe", "high"), "severe", id="rain is the worst"
        ),
        pytest.param(
            (40, 0.3, 1.0), ("high", "high", "high"), "high", id="all three at the same level"
        ),
    ],
)
def test_checkpoint_level_is_the_worst_factor(weather, levels, expected):
    wind, rain, snow = weather

    result = classify_weather(wind, 0, rain, snow, 0)

    assert (result.wind_level.value, result.rain_level.value, result.snow_level.value) == levels
    assert result.level.value == expected


def test_load_rules_change_only_the_wind_level():
    # Heavy rain and snow with a full load and calm air: no load rule applies.
    result = classify_weather(10, 12, 0.3, 1.5, 80_000)

    assert result.wind_level is RiskLevel.LOW
    assert result.rain_level is RiskLevel.HIGH
    assert result.snow_level is RiskLevel.HIGH
    assert result.level is RiskLevel.HIGH
    assert result.load_rule is None


def test_load_rule_is_recorded_even_when_another_factor_is_worse():
    # L3 lifts the wind to Severe, but the snow alone is already No Travel.
    result = classify_weather(40, 0, 0, 3.5, 40_001)

    assert result.wind_level is RiskLevel.SEVERE
    assert result.load_rule == "L3"
    assert result.level is RiskLevel.NO_TRAVEL


def test_thresholds_are_the_ones_in_the_brief():
    assert risk.WIND_MPH == (25.0, 35.0, 45.0, 55.0)
    assert risk.RAIN_IN_HR == (0.10, 0.25, 0.50, 1.00)
    assert risk.SNOW_IN_HR == (0.5, 1.0, 2.0, 3.0)
    assert (risk.L2_LOAD_LB, risk.L3_LOAD_LB) == (30_000, 40_000)
