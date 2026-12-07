"""Immutable data structures used by the pure planning domain."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum

from ..errors import PlannerError


class RiskLevel(IntEnum):
    """Ordered weather risk levels from low to no travel."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def score(self) -> int:
        """Return the numeric score used by recommendation and heatmap logic."""
        return int(self)

    @property
    def value(self) -> str:
        """Return the API identifier for this level."""
        return _RISK_VALUES[self]

    @classmethod
    def from_value(cls, value: str) -> RiskLevel:
        """Parse an API risk identifier."""
        for level, name in _RISK_VALUES.items():
            if name == value:
                return level
        raise ValueError(f"Unknown risk level: {value}")


_RISK_VALUES = {
    RiskLevel.LOW: "low",
    RiskLevel.MODERATE: "moderate",
    RiskLevel.HIGH: "high",
    RiskLevel.SEVERE: "severe",
    RiskLevel.NO_TRAVEL: "no_travel",
}


@dataclass(frozen=True)
class Place:
    """A named geographic point."""

    label: str
    lat: float
    lon: float


@dataclass(frozen=True)
class TripRequest:
    """Validated input for a trip plan."""

    origin: Place
    destination: Place
    depart_at: datetime
    load_lb: float
    interval_mi: int


@dataclass(frozen=True)
class RawRoute:
    """Provider route geometry and timing data before weather is applied."""

    points: tuple[tuple[float, float], ...]
    length_m: float
    duration_s: float
    traffic_delay_s: float = 0
    progress: tuple[tuple[float, float], ...] = ()


@dataclass(frozen=True)
class WeatherSample:
    """Weather values for one checkpoint hour."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class HourlySeries:
    """Hourly weather values for one coordinate."""

    times: tuple[datetime, ...]
    wind_mph: tuple[float | None, ...]
    gust_mph: tuple[float | None, ...]
    rain_in_hr: tuple[float | None, ...]
    snow_in_hr: tuple[float | None, ...]
    showers_in_hr: tuple[float | None, ...] = ()

    def sample_at(self, hour: datetime) -> WeatherSample:
        """Apply missing-value rules and sample the matching UTC hour."""
        try:
            index = self.times.index(hour)
        except ValueError as exc:
            raise PlannerError("weather_unavailable") from exc
        wind = self.wind_mph[index]
        gust = self.gust_mph[index]
        if wind is None and gust is None:
            raise PlannerError("weather_unavailable")
        if wind is None:
            wind = gust
        if gust is None:
            gust = wind
        rain = self.rain_in_hr[index] or 0
        showers = self.showers_in_hr[index] if self.showers_in_hr else 0
        return WeatherSample(
            wind_mph=float(wind),
            gust_mph=float(gust),
            rain_in_hr=round(float(rain) + float(showers or 0), 4),
            snow_in_hr=float(self.snow_in_hr[index] or 0),
        )


@dataclass(frozen=True)
class RiskAssessment:
    """Classification of one weather sample."""

    level: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_rule: str | None = None


@dataclass(frozen=True)
class Checkpoint:
    """A route point with ETA, weather and risk."""

    index: int
    mile: float
    lat: float
    lon: float
    eta: datetime
    weather: WeatherSample
    risk: RiskAssessment


@dataclass(frozen=True)
class Segment:
    """A contiguous route stretch with one risk level."""

    level: RiskLevel
    from_mi: float
    to_mi: float
    coordinates: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class RouteSummary:
    """Aggregated risk and weather values for a route."""

    miles_by_level: dict[str, float]
    average_risk: float
    worst_level: RiskLevel
    max_wind_mph: float
    max_gust_mph: float
    max_rain_in_hr: float
    max_snow_in_hr: float


@dataclass(frozen=True)
class RoutePlan:
    """A complete route presented to the client."""

    id: str
    distance_mi: float
    duration_s: float
    arrive_at: datetime
    traffic_delay_s: float
    bbox: tuple[float, float, float, float]
    checkpoints: tuple[Checkpoint, ...]
    segments: tuple[Segment, ...]
    summary: RouteSummary
    rank: int = 0
    recommended: bool = False


@dataclass(frozen=True)
class Recommendation:
    """Recommendation and the criteria that decided it."""

    route_id: str
    status: str
    decided_by: str
    headline: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class HeatmapGrid:
    """The spatial grid used for the forecast heatmap."""

    start: datetime
    hours: int
    cell_size_m: float
    points: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class TripPlan:
    """Complete plan result."""

    trip: TripRequest
    sampling: int
    routes: tuple[RoutePlan, ...]
    recommendation: Recommendation
    heatmap: HeatmapGrid
    warnings: tuple[str, ...] = ()
