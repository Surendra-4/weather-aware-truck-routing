"""Risk classification and continuous heatmap severity."""

from __future__ import annotations

from .models import RiskAssessment, RiskLevel, WeatherSample


def _band(
    value: float, thresholds: tuple[float, float, float, float], inclusive_last: bool = False
) -> RiskLevel:
    """Classify a scalar against low, moderate, high and severe cutoffs."""
    if value < thresholds[0]:
        return RiskLevel.LOW
    if value < thresholds[1]:
        return RiskLevel.MODERATE
    if value < thresholds[2]:
        return RiskLevel.HIGH
    if value <= thresholds[3] if inclusive_last else value < thresholds[3]:
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def classify_weather(
    wind_mph: float, gust_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float
) -> RiskAssessment:
    """Apply the brief's wind, precipitation and load risk rules."""
    wind = max(wind_mph, gust_mph)
    wind_level = _band(wind, (25, 35, 45, 55))
    load_rule = None
    if 45 <= wind < 55 and load_lb > 30_000:
        wind_level, load_rule = RiskLevel.NO_TRAVEL, "L2"
    elif 35 <= wind < 45 and load_lb > 40_000:
        wind_level, load_rule = RiskLevel.SEVERE, "L3"
    rain_level = _band(rain_in_hr, (0.10, 0.25, 0.50, 1.00), inclusive_last=True)
    snow_level = _band(snow_in_hr, (0.5, 1.0, 2.0, 3.0), inclusive_last=True)
    return RiskAssessment(
        max(wind_level, rain_level, snow_level), wind_level, rain_level, snow_level, load_rule
    )


def sample_weather(wind_mph, gust_mph, rain_in_hr, snow_in_hr) -> WeatherSample:
    """Normalize missing weather values according to the checkpoint rules."""
    if wind_mph is None and gust_mph is None:
        raise ValueError("weather_unavailable")
    wind = gust_mph if wind_mph is None else wind_mph
    gust = wind_mph if gust_mph is None else gust_mph
    return WeatherSample(float(wind), float(gust), float(rain_in_hr or 0), float(snow_in_hr or 0))


def _linear(value: float, anchors: tuple[tuple[float, float], ...]) -> float:
    """Interpolate a monotonic scalar score between anchor points."""
    if value <= anchors[0][0]:
        return anchors[0][1]
    for (x1, y1), (x2, y2) in zip(anchors, anchors[1:], strict=False):
        if value <= x2:
            return y1 + (value - x1) * (y2 - y1) / (x2 - x1)
    return anchors[-1][1]


def heatmap_severity(wind_mph, gust_mph, rain_in_hr, snow_in_hr, load_lb) -> float:
    """Compute continuous 0–1 severity for one heatmap cell and hour."""
    wind = max(wind_mph or 0, gust_mph or 0)
    rain = rain_in_hr or 0
    snow = snow_in_hr or 0
    wind_score = _linear(wind, ((0, 0), (25, 1), (35, 2), (45, 3), (55, 4)))
    rain_score = _linear(rain, ((0, 0), (0.10, 1), (0.25, 2), (0.50, 3), (1.00, 4)))
    snow_score = _linear(snow, ((0, 0), (0.5, 1), (1.0, 2), (2.0, 3), (3.0, 4)))
    if 35 <= wind < 45 and load_lb > 40_000:
        wind_score += 1
    elif 45 <= wind < 55 and load_lb > 30_000:
        wind_score = 4
    return round(min(4, max(wind_score, rain_score, snow_score)) / 4, 2)


classify = classify_weather
severity = heatmap_severity
