"""Orchestrate routing, checkpoint weather and route recommendation."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from planner.domain.checkpoints import (
    checkpoint_miles,
    choose_interval,
    eta_offset_s,
    positions_for_route,
    round_up_hour,
    validate_duration,
)
from planner.domain.corridor import corridor_grid
from planner.domain.models import (
    Checkpoint,
    HeatmapGrid,
    RawRoute,
    RoutePlan,
    TripPlan,
    TripRequest,
)
from planner.domain.recommend import recommend
from planner.domain.risk import classify_weather
from planner.domain.scoring import build_segments, summarize_checkpoints
from planner.domain.units import meters_to_miles
from planner.errors import PlannerError


def _default_routes(origin, destination, depart_at, load_lb, *, now=None):
    from planner.clients.tomtom import fetch_routes

    return fetch_routes(origin, destination, depart_at, load_lb, now=now)


def _default_weather(points, first_hour, last_hour):
    from planner.clients.open_meteo import fetch_hourly

    return fetch_hourly(points, first_hour, last_hour)


def _call_weather(fetch_hourly, points, first_hour, last_hour):
    """Call weather fakes and normalize common mapping/list return forms."""
    try:
        result = fetch_hourly(points, first_hour, last_hour)
    except TypeError:
        result = fetch_hourly(points=points, first_hour=first_hour, last_hour=last_hour)
    if isinstance(result, dict):
        return result
    if isinstance(result, (list, tuple)):
        return {
            tuple(round(v, 3) for v in point): series
            for point, series in zip(points, result, strict=True)
        }
    raise PlannerError("weather_unavailable")


def _series_at(weather, point, hour):
    key = tuple(round(v, 3) for v in point)
    series = weather.get(key)
    if series is None:
        series = weather.get(point)
    if series is None:
        raise PlannerError("weather_unavailable")
    try:
        return series.sample_at(hour)
    except (ValueError, PlannerError) as exc:
        raise PlannerError("weather_unavailable") from exc


def _route_plan(
    route: RawRoute, route_id: str, trip: TripRequest, interval: int, weather: dict
) -> RoutePlan:
    distance = meters_to_miles(route.length_m)
    validate_duration(route.duration_s)
    miles = checkpoint_miles(distance, interval)
    positions = positions_for_route(route, miles)
    checkpoints = []
    for index, (mile, (lat, lon)) in enumerate(zip(miles, positions, strict=True)):
        eta = trip.depart_at + timedelta(seconds=eta_offset_s(route.progress, mile))
        hour = round_up_hour(eta.astimezone(UTC))
        sample = _series_at(weather, (lat, lon), hour)
        risk = classify_weather(
            sample.wind_mph, sample.gust_mph, sample.rain_in_hr, sample.snow_in_hr, trip.load_lb
        )
        checkpoints.append(Checkpoint(index, mile, lat, lon, eta, sample, risk))
    checkpoint_tuple = tuple(checkpoints)
    summary = summarize_checkpoints(checkpoint_tuple, distance)
    segments = build_segments(route, checkpoint_tuple, distance)
    from planner.domain.geo import bbox

    return RoutePlan(
        route_id,
        distance,
        route.duration_s,
        trip.depart_at + timedelta(seconds=route.duration_s),
        route.traffic_delay_s,
        bbox(route.points),
        checkpoint_tuple,
        segments,
        summary,
    )


def plan_trip(
    request: TripRequest,
    *,
    now: datetime | None = None,
    fetch_routes: Callable = _default_routes,
    fetch_hourly: Callable = _default_weather,
) -> TripPlan:
    """Build a complete trip plan using injected provider functions."""
    now = now or datetime.now(UTC)
    try:
        raw_routes = fetch_routes(
            request.origin, request.destination, request.depart_at, request.load_lb, now=now
        )
    except TypeError:
        raw_routes = fetch_routes(
            request.origin, request.destination, request.depart_at, request.load_lb
        )
    if not raw_routes:
        raise PlannerError("no_route_found")
    max_distance = max(meters_to_miles(route.length_m) for route in raw_routes)
    interval = choose_interval(max_distance, request.interval_mi)
    adjusted = interval != request.interval_mi
    warnings = []
    if adjusted:
        warnings.append(
            f"This trip is {round(max_distance, 1)} miles long, so weather is sampled every "
            f"{interval} miles instead of {request.interval_mi}. The free weather service "
            "limits how many points one trip can use."
        )
    all_points = []
    latest_eta = request.depart_at
    for route in raw_routes:
        validate_duration(route.duration_s)
        distance = meters_to_miles(route.length_m)
        for mile, point in zip(
            checkpoint_miles(distance, interval),
            positions_for_route(route, checkpoint_miles(distance, interval)),
            strict=True,
        ):
            all_points.append(point)
            latest_eta = max(
                latest_eta,
                request.depart_at + timedelta(seconds=eta_offset_s(route.progress, mile)),
            )
    first_hour = request.depart_at.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    last_hour = round_up_hour(latest_eta.astimezone(UTC))
    weather = _call_weather(fetch_hourly, all_points, first_hour, last_hour)
    plans = tuple(
        _route_plan(route, chr(65 + idx), request, interval, weather)
        for idx, route in enumerate(raw_routes[:3])
    )
    ranked, recommendation = recommend(plans)
    # Preserve provider order in the response while retaining rank metadata.
    by_id = {route.id: route for route in ranked}
    ordered = tuple(by_id.get(route.id, route) for route in plans)
    grid = corridor_grid([route.points for route in raw_routes[:3]], first_hour)
    heatmap = HeatmapGrid(grid["start"], grid["hours"], grid["cell_size_m"], grid["points"])
    if len(plans) < 3:
        warnings.append(f"Only {len(plans)} distinct route(s) were found for this trip.")
    return TripPlan(request, interval, ordered, recommendation, heatmap, tuple(warnings))
