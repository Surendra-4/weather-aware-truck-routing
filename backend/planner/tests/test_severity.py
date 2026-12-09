"""The continuous 0-1 severity drawn by the heatmap (PLAN.md M2.7, rules in 6.8)."""

import math
import random

import pytest

from planner.domain import risk
from planner.domain.risk import classify_weather, heatmap_severity

LOADS = (0, 30_000, 30_001, 40_000, 40_001, 80_000)
WINDS = [step * 2.5 for step in range(29)]  # 0 to 70 mph
RAINS = [step * 0.05 for step in range(25)]  # 0 to 1.2 in/hr
SNOWS = [step * 0.25 for step in range(15)]  # 0 to 3.5 in/hr


def _score(wind, gust, rain, snow, load_lb) -> float:
    """Return the unrounded 0-4 score of PLAN.md 6.8 from the module's own score lines."""
    wind_score = risk._score(max(wind, gust), risk.WIND_MPH)
    load_rule = classify_weather(wind, gust, rain, snow, load_lb).load_rule
    if load_rule == "L2":
        wind_score = 4.0
    elif load_rule == "L3":
        wind_score += 1.0
    rain_score = risk._score(rain, risk.RAIN_IN_HR)
    snow_score = risk._score(snow, risk.SNOW_IN_HR)
    return min(4.0, max(wind_score, rain_score, snow_score))


def _away_from(rng: random.Random, top: float, bounds, margin: float = 0.01) -> float:
    """Return a random value from 0 to ``top`` at least ``margin`` from every threshold.

    Half the values are calm (below the first threshold), so that a sample of
    four factors is quite often Low overall.
    """
    high = bounds[0] if rng.random() < 0.5 else top
    while True:
        value = rng.uniform(0, high)
        if all(abs(value - bound) >= margin for bound in bounds):
            return value


# ---- anchors ----


@pytest.mark.parametrize(
    ("wind", "expected"),
    [(0, 0.0), (12.5, 0.12), (25, 0.25), (30, 0.38), (35, 0.5), (45, 0.75), (55, 1.0), (70, 1.0)],
)
def test_wind_severity_anchors(wind, expected):
    assert heatmap_severity(wind, 0, 0, 0, 0) == expected


@pytest.mark.parametrize(
    ("rain", "expected"),
    [(0, 0.0), (0.05, 0.12), (0.10, 0.25), (0.25, 0.5), (0.50, 0.75), (1.00, 1.0), (2.5, 1.0)],
)
def test_rain_severity_anchors(rain, expected):
    assert heatmap_severity(0, 0, rain, 0, 0) == expected


@pytest.mark.parametrize(
    ("snow", "expected"),
    [(0, 0.0), (0.5, 0.25), (1.0, 0.5), (1.5, 0.62), (2.0, 0.75), (3.0, 1.0), (6.0, 1.0)],
)
def test_snow_severity_anchors(snow, expected):
    assert heatmap_severity(0, 0, 0, snow, 0) == expected


def test_severity_is_the_worst_factor():
    assert heatmap_severity(25, 0, 0.25, 0.5, 0) == 0.5
    assert heatmap_severity(45, 0, 0.10, 0.0, 0) == 0.75
    assert heatmap_severity(10, 0, 0.05, 3.0, 0) == 1.0


def test_severity_uses_the_higher_of_wind_and_gust():
    assert heatmap_severity(10, 35, 0, 0, 0) == 0.5
    assert heatmap_severity(35, 10, 0, 0, 0) == 0.5


def test_ordinary_weather_is_visible():
    # A 12 mph breeze is Low on the route but still shows faintly on the map.
    assert 0 < heatmap_severity(12, 14, 0, 0, 0) < 0.25


# ---- load rules ----


@pytest.mark.parametrize(
    ("wind", "load_lb", "expected"),
    [
        pytest.param(40, 40_000, 0.62, id="wind 40 at 40,000: score 2.5"),
        pytest.param(40, 40_001, 0.88, id="wind 40 at 40,001: score 2.5 + 1"),
        pytest.param(35, 40_001, 0.75, id="wind 35 at 40,001: score 2 + 1"),
        pytest.param(34.9, 80_000, 0.5, id="wind 34.9: L3 does not apply"),
        pytest.param(50, 30_000, 0.88, id="wind 50 at 30,000: score 3.5"),
        pytest.param(50, 30_001, 1.0, id="wind 50 at 30,001: L2"),
        pytest.param(45, 30_001, 1.0, id="wind 45 at 30,001: L2"),
        pytest.param(44.9, 30_001, 0.75, id="wind 44.9 at 30,001: L2 does not apply"),
    ],
)
def test_load_rules_raise_the_wind_severity(wind, load_lb, expected):
    assert heatmap_severity(wind, 0, 0, 0, load_lb) == expected


def test_load_rules_follow_the_gust():
    assert heatmap_severity(10, 40, 0, 0, 40_001) == 0.88
    assert heatmap_severity(10, 50, 0, 0, 30_001) == 1.0


def test_load_does_not_change_rain_or_snow_severity():
    assert heatmap_severity(0, 0, 0.25, 0, 80_000) == heatmap_severity(0, 0, 0.25, 0, 0)
    assert heatmap_severity(0, 0, 0, 1.0, 80_000) == heatmap_severity(0, 0, 0, 1.0, 0)


# ---- shape ----


@pytest.mark.parametrize("load_lb", LOADS)
def test_severity_never_decreases_as_wind_or_gust_rises(load_lb):
    for rain, snow in [(0.0, 0.0), (0.2, 0.0), (0.0, 1.2), (0.6, 2.5)]:
        by_wind = [heatmap_severity(wind, 0, rain, snow, load_lb) for wind in WINDS]
        by_gust = [heatmap_severity(20, gust, rain, snow, load_lb) for gust in WINDS]
        assert by_wind == sorted(by_wind)
        assert by_gust == sorted(by_gust)


@pytest.mark.parametrize("load_lb", LOADS)
def test_severity_never_decreases_as_rain_or_snow_rises(load_lb):
    for wind in (0.0, 20.0, 37.0, 48.0):
        by_rain = [heatmap_severity(wind, 0, rain, 0.3, load_lb) for rain in RAINS]
        by_snow = [heatmap_severity(wind, 0, 0.05, snow, load_lb) for snow in SNOWS]
        assert by_rain == sorted(by_rain)
        assert by_snow == sorted(by_snow)


@pytest.mark.parametrize("wind", WINDS)
def test_severity_never_decreases_as_the_load_rises(wind):
    by_load = [heatmap_severity(wind, 0, 0.05, 0.2, load_lb) for load_lb in LOADS]

    assert by_load == sorted(by_load)


@pytest.mark.parametrize("load_lb", LOADS)
def test_severity_stays_between_0_and_1_with_two_decimals(load_lb):
    for wind in WINDS:
        for rain in RAINS[::4]:
            for snow in SNOWS[::3]:
                severity = heatmap_severity(wind, wind / 2, rain, snow, load_lb)
                assert 0.0 <= severity <= 1.0
                assert severity == round(severity, 2)


def test_whole_part_of_the_score_is_the_classified_level():
    """Away from the thresholds, floor(score) equals the level score of PLAN.md 6.3."""
    rng = random.Random(20261208)
    seen = set()
    for _ in range(200):
        wind = _away_from(rng, 70, risk.WIND_MPH)
        gust = _away_from(rng, 70, risk.WIND_MPH)
        rain = _away_from(rng, 1.3, risk.RAIN_IN_HR)
        snow = _away_from(rng, 3.6, risk.SNOW_IN_HR)
        load_lb = rng.choice(LOADS)

        score = _score(wind, gust, rain, snow, load_lb)
        level = classify_weather(wind, gust, rain, snow, load_lb).level

        assert math.floor(score) == level.score, (wind, gust, rain, snow, load_lb)
        assert heatmap_severity(wind, gust, rain, snow, load_lb) == round(score / 4, 2)
        seen.add(level.score)
    # The sample reaches every level, so the check is not vacuous.
    assert seen == {0, 1, 2, 3, 4}


@pytest.mark.parametrize("load_lb", [0, 30_001, 40_001])
def test_whole_part_of_the_wind_score_is_the_wind_level(load_lb):
    rng = random.Random(load_lb + 1)
    for _ in range(200):
        wind = _away_from(rng, 70, risk.WIND_MPH)

        score = _score(wind, 0, 0, 0, load_lb)

        assert math.floor(score) == classify_weather(wind, 0, 0, 0, load_lb).wind_level.score


# ---- missing values ----


def test_missing_precipitation_counts_as_zero():
    assert heatmap_severity(30, 30, None, None, 0) == heatmap_severity(30, 30, 0, 0, 0)


def test_missing_gust_uses_the_wind_and_the_other_way_round():
    assert heatmap_severity(30, None, 0, 0, 0) == 0.38
    assert heatmap_severity(None, 30, 0, 0, 0) == 0.38


def test_both_wind_values_missing_score_the_wind_as_zero():
    assert heatmap_severity(None, None, None, None, 80_000) == 0.0
    assert heatmap_severity(None, None, 0.25, None, 0) == 0.5
    assert heatmap_severity(None, None, None, 3.0, 0) == 1.0
