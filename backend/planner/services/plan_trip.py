"""Build a trip plan: routes, weather at each checkpoint, risk, and a recommendation."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from planner.clients import open_meteo, tomtom
from planner.domain.checkpoints import (
    checkpoint_miles,
    choose_interval,
    eta_offset_s,
    floor_hour,
    positions_at_miles,
    round_up_hour,
    validate_duration,
)
from planner.domain.constants import (
    HEATMAP_HOURS,
    HEATMAP_MAX_CELLS,
    HEATMAP_MIN_CELLS,
    MAX_ROUTES,
    ROUTE_MAX_POINTS,
    ROUTE_SIMPLIFY_START_M,
    WEATHER_POINTS_PER_PLAN,
)
from planner.domain.corridor import corridor_grid
from planner.domain.geo import Point, bbox, cumulative_distances, simplify_to_limit
from planner.domain.models import (
    Checkpoint,
    HeatmapGrid,
    HourlySeries,
    PlanTimings,
    RawRoute,
    RoutePlan,
    Sampling,
    TripPlan,
    TripRequest,
)
from planner.domain.recommend import recommend
from planner.domain.risk import classify_weather
from planner.domain.scoring import build_segments, summarize_checkpoints
from planner.domain.units import meters_to_miles
from planner.errors import PlannerError

FetchRoutes = Callable[..., list[RawRoute]]
FetchHourly = Callable[[list[Point], datetime, datetime], dict[Point, HourlySeries]]


def weather_key(point: Point) -> Point:
    """Return the key a point's forecast is stored under: its position to 3 decimals."""
    return round(point[0], 3), round(point[1], 3)


@dataclass(frozen=True)
class _Sampled:
    """A route with the places and times at which its weather is read."""

    route: RawRoute
    distance_mi: float
    cumulative: list[float]
    miles: list[float]
    positions: list[Point]
    etas: list[datetime]


def _sample(route: RawRoute, depart_at: datetime, interval: int) -> _Sampled:
    distance_mi = meters_to_miles(route.length_m)
    cumulative = cumulative_distances(route.points)
    miles = checkpoint_miles(distance_mi, interval)
    return _Sampled(
        route=route,
        distance_mi=distance_mi,
        cumulative=cumulative,
        miles=miles,
        positions=positions_at_miles(route.points, cumulative, route.length_m, miles),
        etas=[depart_at + timedelta(seconds=eta_offset_s(route.progress, mile)) for mile in miles],
    )


def _route_plan(
    sampled: _Sampled,
    route_id: str,
    trip: TripRequest,
    weather: dict[Point, HourlySeries],
) -> tuple[RoutePlan, list[Point]]:
    """Classify every checkpoint of one route and describe the route.

    Also returns the simplified geometry, which the corridor grid is built from.
    """
    route = sampled.route
    checkpoints = []
    for index, (mile, position, eta) in enumerate(
        zip(sampled.miles, sampled.positions, sampled.etas, strict=True)
    ):
        series = weather.get(weather_key(position))
        if series is None:
            raise PlannerError("weather_unavailable")
        # The forecast hour that contains the ETA is the one stamped at its end.
        sample = series.sample_at(round_up_hour(eta))
        risk = classify_weather(
            sample.wind_mph, sample.gust_mph, sample.rain_in_hr, sample.snow_in_hr, trip.load_lb
        )
        checkpoints.append(Checkpoint(index, mile, position[0], position[1], eta, sample, risk))

    # All distance and time maths above used the full geometry. The simplified
    # one is only for drawing.
    kept = simplify_to_limit(route.points, ROUTE_MAX_POINTS, ROUTE_SIMPLIFY_START_M)
    simplified = [route.points[i] for i in kept]
    plan = RoutePlan(
        id=route_id,
        distance_mi=sampled.distance_mi,
        duration_s=route.duration_s,
        arrive_at=trip.depart_at + timedelta(seconds=route.duration_s),
        traffic_delay_s=route.traffic_delay_s,
        bbox=bbox(simplified),
        checkpoints=tuple(checkpoints),
        segments=build_segments(
            route.points, sampled.cumulative, route.length_m, kept, checkpoints, sampled.distance_mi
        ),
        summary=summarize_checkpoints(checkpoints, sampled.distance_mi),
    )
    return plan, simplified


def heatmap_cell_budget(checkpoint_count: int) -> int:
    """Return how many heatmap cells a plan may have.

    The plan's checkpoints and its heatmap cells share one budget of weather
    points, so a plan with few checkpoints gets a finer heatmap.
    """
    spare = WEATHER_POINTS_PER_PLAN - checkpoint_count
    return max(HEATMAP_MIN_CELLS, min(HEATMAP_MAX_CELLS, spare))


def plan_trip(
    request: TripRequest,
    *,
    now: datetime,
    fetch_routes: FetchRoutes = tomtom.fetch_routes,
    fetch_hourly: FetchHourly = open_meteo.fetch_hourly,
) -> TripPlan:
    """Return a complete plan, or raise a ``PlannerError``. There are no partial plans.

    ``now`` and the two provider functions are parameters so that tests can pass
    a fixed time and fakes.
    """
    started = time.perf_counter()
    raw_routes = fetch_routes(
        request.origin, request.destination, request.depart_at, request.load_lb, now=now
    )[:MAX_ROUTES]
    routes_done = time.perf_counter()
    if not raw_routes:
        raise PlannerError("no_route_found")

    for route in raw_routes:
        validate_duration(route.duration_s)
    route_miles = [meters_to_miles(route.length_m) for route in raw_routes]
    interval = choose_interval(route_miles, request.interval_mi)
    sampling = Sampling(request.interval_mi, interval, sum(route_miles))
    sampled = [_sample(route, request.depart_at, interval) for route in raw_routes]

    # One forecast window covers every checkpoint: from the departure hour to
    # the hour that contains the latest arrival.
    positions = [position for item in sampled for position in item.positions]
    latest_eta = max(eta for item in sampled for eta in item.etas)
    first_hour = floor_hour(request.depart_at)
    weather_started = time.perf_counter()
    weather = fetch_hourly(positions, first_hour, round_up_hour(latest_eta))
    weather_done = time.perf_counter()

    plans = []
    geometries = []
    for index, item in enumerate(sampled):
        plan, simplified = _route_plan(item, chr(ord("A") + index), request, weather)
        plans.append(plan)
        geometries.append(simplified)
    ranked, recommendation = recommend(plans)

    cell_size_m, cells = corridor_grid(geometries, heatmap_cell_budget(len(positions)))
    heatmap = HeatmapGrid(first_hour, HEATMAP_HOURS, cell_size_m, cells)

    warnings = []
    if len(plans) < MAX_ROUTES:
        warnings.append(f"Only {len(plans)} distinct route(s) were found for this trip.")

    finished = time.perf_counter()
    routes_ms = (routes_done - started) * 1000
    weather_ms = (weather_done - weather_started) * 1000
    timings = PlanTimings(
        routes_ms=routes_ms,
        weather_ms=weather_ms,
        compute_ms=(finished - started) * 1000 - routes_ms - weather_ms,
    )
    return TripPlan(request, sampling, ranked, recommendation, heatmap, tuple(warnings), timings)
