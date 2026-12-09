"""Risk classification of weather, and the continuous severity used by the heatmap.

All thresholds come from the assignment's risk table and load rules and live here:

    Condition   Low     Moderate    High        Severe      No Travel
    Wind (mph)  < 25    25–34       35–44       45–54       >= 55
    Rain (in/h) < 0.10  0.10–0.25   0.25–0.50   0.50–1.00   > 1.00
    Snow (in/h) < 0.5   0.5–1.0     1.0–2.0     2.0–3.0     > 3.0

A value that sits on a boundary belongs to the higher level, except at the top
of the rain and snow columns, which the assignment writes as "greater than".
"""

from __future__ import annotations

from .models import RiskAssessment, RiskLevel

# Lower bounds of Moderate, High, Severe and No Travel.
WIND_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)

# Load rules. They apply to the wind level only.
#   L1: 55 mph or more is No Travel for any load (already the top wind band).
#   L2: 45–54 mph with more than 30,000 lb is No Travel.
#   L3: 35–44 mph with more than 40,000 lb is Severe.
L2_LOAD_LB = 30_000
L3_LOAD_LB = 40_000


def _level(
    value: float, bounds: tuple[float, float, float, float], top_inclusive: bool
) -> RiskLevel:
    """Classify a value against the lower bounds of Moderate to No Travel.

    With ``top_inclusive`` the last bound itself is No Travel (wind: ">= 55").
    Without it the last bound is still Severe (rain: "> 1.00").
    """
    moderate, high, severe, no_travel = bounds
    if value < moderate:
        return RiskLevel.LOW
    if value < high:
        return RiskLevel.MODERATE
    if value < severe:
        return RiskLevel.HIGH
    if value < no_travel or (value == no_travel and not top_inclusive):
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def _load_rule(wind: float, load_lb: float) -> str | None:
    """Return the load rule that applies to this wind and cargo weight, if any."""
    _, high, severe, no_travel = WIND_MPH
    if severe <= wind < no_travel and load_lb > L2_LOAD_LB:
        return "L2"
    if high <= wind < severe and load_lb > L3_LOAD_LB:
        return "L3"
    return None


def classify_weather(
    wind_mph: float, gust_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float
) -> RiskAssessment:
    """Apply the assignment's risk table and load rules to one checkpoint's weather.

    Wind is the higher of sustained wind and gust. The checkpoint's level is the
    worst of its wind level (after the load rules), rain level and snow level.
    """
    wind = max(wind_mph, gust_mph)
    wind_level = _level(wind, WIND_MPH, top_inclusive=True)
    load_rule = _load_rule(wind, load_lb)
    if load_rule == "L2":
        wind_level = RiskLevel.NO_TRAVEL
    elif load_rule == "L3":
        wind_level = RiskLevel.SEVERE
    rain_level = _level(rain_in_hr, RAIN_IN_HR, top_inclusive=False)
    snow_level = _level(snow_in_hr, SNOW_IN_HR, top_inclusive=False)
    return RiskAssessment(
        level=max(wind_level, rain_level, snow_level),
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_rule=load_rule,
    )


def _score(value: float, bounds: tuple[float, float, float, float]) -> float:
    """Return a 0–4 score that rises in straight lines through the level bounds.

    The score is 0 at 0, 1 at the Moderate bound, 2 at High, 3 at Severe and 4 at
    No Travel and above, so its whole part is the level away from the boundaries.
    """
    previous = 0.0
    for step, bound in enumerate(bounds):
        if value < bound:
            return step + (value - previous) / (bound - previous)
        previous = bound
    return float(len(bounds))


def heatmap_severity(
    wind_mph: float | None,
    gust_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
    load_lb: float,
) -> float:
    """Return a continuous 0–1 severity for one heatmap cell and hour.

    It uses the same thresholds and load rules as ``classify_weather``, but
    rises smoothly between them so that ordinary weather is visible on the map.
    A missing value counts as calm; the heatmap never fails because of one.
    """
    wind = max(wind_mph or 0.0, gust_mph or 0.0)
    wind_score = _score(wind, WIND_MPH)
    load_rule = _load_rule(wind, load_lb)
    if load_rule == "L2":
        wind_score = 4.0
    elif load_rule == "L3":
        wind_score += 1.0
    worst = max(
        wind_score, _score(rain_in_hr or 0.0, RAIN_IN_HR), _score(snow_in_hr or 0.0, SNOW_IN_HR)
    )
    return round(min(4.0, worst) / 4, 2)
