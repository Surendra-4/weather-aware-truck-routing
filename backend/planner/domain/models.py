"""Immutable data structures used by the pure planning domain."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum

from ..errors import PlannerError
from .geo import Point, cumulative_distances


class RiskLevel(IntEnum):
    """Ordered weather risk levels from low to no travel."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def score(self) -> int:
        """Return the level as a number from 0 (Low) to 4 (No Travel).

        It weights the miles in a route's average risk and is the ``score`` the
        API reports for a checkpoint.
        """
        return int(self)

    @property
    def value(self) -> str:
        """Return the API identifier for this level: its name in lower case."""
        return self.name.lower()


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
    """Provider route geometry and timing data before weather is applied.

    ``progress`` holds (metres, seconds) knots along the route, from (0, 0) to
    (length, duration). ``cumulative`` is the distance in metres from the first
    point to each point, measured along the line. Measuring it is the slowest
    step for a long route, so it is done once: by whoever builds the route, or
    here when they have not.
    """

    points: tuple[tuple[float, float], ...]
    length_m: float
    duration_s: float
    traffic_delay_s: float
    progress: tuple[tuple[float, float], ...]
    cumulative: tuple[float, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        if not self.cumulative:
            object.__setattr__(self, "cumulative", tuple(cumulative_distances(self.points)))


@dataclass(frozen=True)
class WeatherSample:
    """Weather values for one checkpoint hour."""

    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float

    @property
    def effective_wind_mph(self) -> float:
        """Return the wind that risk is judged by: the higher of sustained wind and gust."""
        return max(self.wind_mph, self.gust_mph)


@dataclass(frozen=True)
class HourlySeries:
    """Hourly forecast values for one place.

    ``times`` holds UTC hour timestamps. The other tuples have one value per
    hour, and any value may be missing (``None``). Rain and showers are kept
    apart as the weather service sends them and added together when read.
    """

    times: tuple[datetime, ...]
    wind_mph: tuple[float | None, ...]
    gust_mph: tuple[float | None, ...]
    rain_in_hr: tuple[float | None, ...]
    snow_in_hr: tuple[float | None, ...]
    showers_in_hr: tuple[float | None, ...] = ()

    def raw_at(self, hour: datetime) -> tuple[float | None, float | None, float, float]:
        """Return (wind, gust, rain, snow) for an hour, with missing wind left as None.

        Missing rain, showers or snow count as 0. Rain is rain plus showers,
        rounded only to remove floating-point noise from the sum. An hour that
        is not in the series, or a series cut short, is ``weather_unavailable``.
        """
        try:
            index = self.times.index(hour)
            showers = self.showers_in_hr[index] if self.showers_in_hr else 0
            rain = round(float(self.rain_in_hr[index] or 0) + float(showers or 0), 4)
            snow = float(self.snow_in_hr[index] or 0)
            return self.wind_mph[index], self.gust_mph[index], rain, snow
        except (ValueError, IndexError) as exc:
            raise PlannerError("weather_unavailable") from exc

    def sample_at(self, hour: datetime) -> WeatherSample:
        """Return the weather used to classify a checkpoint at an hour.

        A missing gust takes the sustained wind and the other way round. With
        both missing there is nothing to classify: ``weather_unavailable``.
        """
        wind, gust, rain, snow = self.raw_at(hour)
        if wind is None and gust is None:
            raise PlannerError("weather_unavailable")
        if wind is None:
            wind = gust
        if gust is None:
            gust = wind
        return WeatherSample(float(wind), float(gust), rain, snow)


# A weather source: given points and the first and last hour, it returns each
# point's forecast under ``weather_key(point)``.
FetchHourly = Callable[[list[Point], datetime, datetime], dict[Point, HourlySeries]]


def weather_key(point: Point) -> Point:
    """Return the key a point's forecast is stored under: its position to 3 decimals."""
    return round(point[0], 3), round(point[1], 3)


def forecast_at(weather: dict[Point, HourlySeries], point: Point) -> HourlySeries:
    """Return the forecast for a point, or raise ``weather_unavailable`` if there is none."""
    series = weather.get(weather_key(point))
    if series is None:
        raise PlannerError("weather_unavailable")
    return series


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
class HeatmapSeverity:
    """Severity of every grid cell for each hour: ``severity[cell][hour]``."""

    start: datetime
    hours: int
    times: tuple[datetime, ...]
    severity: tuple[tuple[float, ...], ...]


@dataclass(frozen=True)
class Sampling:
    """The interval the driver asked for and the one the plan used."""

    requested_interval_mi: int
    interval_mi: int
    total_route_mi: float

    @property
    def adjusted(self) -> bool:
        return self.interval_mi != self.requested_interval_mi


@dataclass(frozen=True)
class PlanTimings:
    """Where the time to build a plan went, in milliseconds."""

    routes_ms: float
    weather_ms: float
    compute_ms: float


@dataclass(frozen=True)
class RoutePreview:
    """A route as the routing service found it: its line and totals, before any weather."""

    id: str
    distance_mi: float
    duration_s: float
    bbox: tuple[float, float, float, float]
    line: tuple[Point, ...]


@dataclass(frozen=True)
class RoutesFound:
    """The first news of a plan: its routes, how many checkpoints get a forecast,
    and hour 0 of that forecast (the departure floored to the hour)."""

    routes: tuple[RoutePreview, ...]
    checkpoints: int
    forecast_start: datetime


@dataclass(frozen=True)
class TripPlan:
    """Complete plan result."""

    trip: TripRequest
    sampling: Sampling
    routes: tuple[RoutePlan, ...]
    recommendation: Recommendation
    heatmap: HeatmapGrid
    warnings: tuple[str, ...]
    timings: PlanTimings
