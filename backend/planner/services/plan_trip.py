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
    MAX_ROUTES,
    ROUTE_MAX_POINTS,
    ROUTE_SIMPLIFY_START_M,
)
from planner.domain.corridor import corridor_grid
from planner.domain.geo import Point, bbox, simplify_to_limit
from planner.domain.models import (
    Checkpoint,
    FetchHourly,
    HeatmapGrid,
    HourlySeries,
    PlanTimings,
    RawRoute,
    RoutePlan,
    RoutePreview,
    RoutesFound,
    Sampling,
    TripPlan,
    TripRequest,
    forecast_at,
)
from planner.domain.recommend import recommend
from planner.domain.risk import classify_weather
from planner.domain.scoring import build_segments, summarize_checkpoints
from planner.domain.units import meters_to_miles
from planner.errors import PlannerError

FetchRoutes = Callable[..., list[RawRoute]]


@dataclass(frozen=True)
class _Sampled:
    """A route with the places and times at which its weather is read, and its line for drawing."""

    route: RawRoute
    distance_mi: float
    miles: list[float]
    positions: list[Point]
    etas: list[datetime]
    # The points kept for drawing, as indices and as the line they make. All
    # distance and time maths uses the full geometry.
    kept: list[int]
    line: list[Point]


def _sample(route: RawRoute, depart_at: datetime, interval: int) -> _Sampled:
    distance_mi = meters_to_miles(route.length_m)
    miles = checkpoint_miles(distance_mi, interval)
    kept = simplify_to_limit(route.points, ROUTE_MAX_POINTS, ROUTE_SIMPLIFY_START_M)
    return _Sampled(
        route=route,
        distance_mi=distance_mi,
        miles=miles,
        positions=positions_at_miles(route.points, route.cumulative, route.length_m, miles),
        etas=[depart_at + timedelta(seconds=eta_offset_s(route.progress, mile)) for mile in miles],
        kept=kept,
        line=[route.points[i] for i in kept],
    )


def _route_id(index: int) -> str:
    """Return the letter a route is known by: A for the routing service's first, then B, C."""
    return chr(ord("A") + index)


def _route_plan(
    sampled: _Sampled,
    route_id: str,
    trip: TripRequest,
    weather: dict[Point, HourlySeries],
) -> RoutePlan:
    """Classify every checkpoint of one route and describe the route."""
    route = sampled.route
    checkpoints = []
    for index, (mile, position, eta) in enumerate(
        zip(sampled.miles, sampled.positions, sampled.etas, strict=True)
    ):
        # The forecast hour that contains the ETA is the one stamped at its end.
        sample = forecast_at(weather, position).sample_at(round_up_hour(eta))
        risk = classify_weather(
            sample.wind_mph, sample.gust_mph, sample.rain_in_hr, sample.snow_in_hr, trip.load_lb
        )
        checkpoints.append(Checkpoint(index, mile, position[0], position[1], eta, sample, risk))

    return RoutePlan(
        id=route_id,
        distance_mi=sampled.distance_mi,
        duration_s=route.duration_s,
        arrive_at=trip.depart_at + timedelta(seconds=route.duration_s),
        traffic_delay_s=route.traffic_delay_s,
        bbox=bbox(sampled.line),
        checkpoints=tuple(checkpoints),
        segments=build_segments(
            route.points, route.cumulative, route.length_m, sampled.kept, checkpoints
        ),
        summary=summarize_checkpoints(checkpoints, sampled.distance_mi),
    )


@dataclass(frozen=True)
class FoundRoutes:
    """A trip's routes with their checkpoints placed, waiting for the weather.

    It is the halfway point of a plan, kept so that a caller can report the
    routes before the forecast has been read. It is not a result.
    """

    trip: TripRequest
    sampling: Sampling
    sampled: list[_Sampled]
    routes_ms: float
    # Our own computing so far, without the routing service's time.
    compute_ms: float

    def preview(self) -> RoutesFound:
        """Return what can be shown of the routes before their weather is known."""
        return RoutesFound(
            routes=tuple(
                RoutePreview(
                    _route_id(index),
                    item.distance_mi,
                    item.route.duration_s,
                    bbox(item.line),
                    tuple(item.line),
                )
                for index, item in enumerate(self.sampled)
            ),
            checkpoints=sum(len(item.positions) for item in self.sampled),
            forecast_start=floor_hour(self.trip.depart_at),
        )


def find_routes(
    request: TripRequest, *, now: datetime, fetch_routes: FetchRoutes = tomtom.fetch_routes
) -> FoundRoutes:
    """Ask for a trip's routes and place the checkpoints along them.

    ``now`` and the provider function are parameters so that tests can pass a
    fixed time and a fake.
    """
    started = time.perf_counter()
    raw_routes = fetch_routes(
        request.origin, request.destination, request.depart_at, request.load_lb, now=now
    )[:MAX_ROUTES]
    routes_ms = (time.perf_counter() - started) * 1000
    if not raw_routes:
        raise PlannerError("no_route_found")

    for route in raw_routes:
        validate_duration(route.duration_s)
    route_miles = [meters_to_miles(route.length_m) for route in raw_routes]
    interval = choose_interval(route_miles, request.interval_mi)
    sampling = Sampling(request.interval_mi, interval, sum(route_miles))
    sampled = [_sample(route, request.depart_at, interval) for route in raw_routes]
    compute_ms = (time.perf_counter() - started) * 1000 - routes_ms
    return FoundRoutes(request, sampling, sampled, routes_ms, compute_ms)


def finish_plan(
    found: FoundRoutes, *, fetch_hourly: FetchHourly = open_meteo.fetch_hourly
) -> TripPlan:
    """Read the forecast at every checkpoint, score the routes and recommend one."""
    started = time.perf_counter()
    request, sampled = found.trip, found.sampled

    # One forecast window covers every checkpoint: from the departure hour to
    # the hour that contains the latest arrival.
    positions = [position for item in sampled for position in item.positions]
    latest_eta = max(eta for item in sampled for eta in item.etas)
    first_hour = floor_hour(request.depart_at)
    weather_started = time.perf_counter()
    weather = fetch_hourly(positions, first_hour, round_up_hour(latest_eta))
    weather_ms = (time.perf_counter() - weather_started) * 1000

    plans = [
        _route_plan(item, _route_id(index), request, weather) for index, item in enumerate(sampled)
    ]
    ranked, recommendation = recommend(plans)

    cell_size_m, cells = corridor_grid([item.line for item in sampled])
    heatmap = HeatmapGrid(first_hour, HEATMAP_HOURS, cell_size_m, cells)

    warnings = []
    if len(plans) < MAX_ROUTES:
        warnings.append(f"Only {len(plans)} distinct route(s) were found for this trip.")

    timings = PlanTimings(
        routes_ms=found.routes_ms,
        weather_ms=weather_ms,
        compute_ms=found.compute_ms + (time.perf_counter() - started) * 1000 - weather_ms,
    )
    return TripPlan(
        request, found.sampling, ranked, recommendation, heatmap, tuple(warnings), timings
    )


def plan_trip(
    request: TripRequest,
    *,
    now: datetime,
    fetch_routes: FetchRoutes = tomtom.fetch_routes,
    fetch_hourly: FetchHourly = open_meteo.fetch_hourly,
) -> TripPlan:
    """Return a complete plan, or raise a ``PlannerError``. There are no partial plans."""
    found = find_routes(request, now=now, fetch_routes=fetch_routes)
    return finish_plan(found, fetch_hourly=fetch_hourly)


def prepare_routes(
    request: TripRequest, *, now: datetime, fetch_routes: FetchRoutes = tomtom.fetch_routes
) -> None:
    """Find a trip's routes ahead of its plan.

    The routing service is most of the wait for a plan. The page asks for this
    as soon as both places are chosen; the routes are kept for
    ``ROUTE_CACHE_TTL_S`` and the plan that follows starts from them.
    """
    fetch_routes(request.origin, request.destination, request.depart_at, request.load_lb, now=now)
