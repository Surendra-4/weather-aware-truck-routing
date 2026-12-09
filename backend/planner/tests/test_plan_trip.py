"""The plan service with fake providers, and its computing time (PLAN.md M4.1 and M7.2)."""

import math
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from planner.domain.checkpoints import floor_hour
from planner.domain.constants import HEATMAP_MAX_CELLS
from planner.domain.models import (
    HourlySeries,
    Place,
    RawRoute,
    RiskLevel,
    TripRequest,
    weather_key,
)
from planner.domain.units import miles_to_meters
from planner.errors import PlannerError
from planner.serializers import sampling_reason
from planner.services import plan_trip as plan_trip_module
from planner.services.plan_trip import find_routes, finish_plan, plan_trip, prepare_routes
from planner.tests.fakes import fake_routes, fake_weather, raising

NOW = datetime(2026, 12, 8, 20, tzinfo=UTC)
HOUR = timedelta(hours=1)
LOW, SEVERE = RiskLevel.LOW, RiskLevel.SEVERE


def _trip(*, depart_at=NOW, load_lb=42_000, interval_mi=25) -> TripRequest:
    origin = Place("Fixture origin", 0.0, 0.0)
    destination = Place("Fixture destination", 1.0, 1.0)
    return TripRequest(origin, destination, depart_at, load_lb, interval_mi)


def _plan(trip: TripRequest | None = None, *, routes=fake_routes, weather=fake_weather):
    return plan_trip(trip or _trip(), now=NOW, fetch_routes=routes, fetch_hourly=weather)


def _road(miles: float, *, lat: float = 0.0, mph: float = 50.0, progress=None) -> RawRoute:
    """Return a straight road east along a parallel that the routing service says is ``miles`` long.

    Mile ``m`` is at longitude ``m / 100``, whatever the line measures.
    """
    length_m = miles_to_meters(miles)
    duration_s = miles / mph * 3600
    knots = progress or ((0.0, 0.0), (length_m, duration_s))
    return RawRoute(((lat, 0.0), (lat, miles / 100)), length_m, duration_s, 0, knots)


def _routes(*roads: RawRoute):
    """Return a fake routing service that answers with these roads."""

    def fetch(origin, destination, depart_at, load_lb, *, now):
        return list(roads)

    return fetch


def _series(start: datetime, end: datetime, wind) -> HourlySeries:
    hours = int((end - start).total_seconds() // 3600) + 1
    times = tuple(start + HOUR * index for index in range(hours))
    winds = tuple(wind(index) for index in range(hours))
    calm = (0.0,) * hours
    return HourlySeries(times, winds, winds, calm, calm)


def _calm(points, start, end):
    """Fake weather: a steady 10 mph everywhere."""
    series = _series(start, end, lambda index: 10.0)
    return {weather_key(point): series for point in points}


def _hour_stamped(points, start, end):
    """Fake weather whose wind speed is the number of hours since the window's first hour."""
    series = _series(start, end, float)
    return {weather_key(point): series for point in points}


class _Recorded:
    """Wrap a fake weather source and remember what it was asked for."""

    def __init__(self, source):
        self.source = source
        self.calls = []

    def __call__(self, points, start, end):
        self.calls.append((list(points), start, end))
        return self.source(points, start, end)


# ---- a whole plan, worked out by hand ----
#
# fakes.py: route A is 120 miles, B is 110 and C is 100, all at 50 mph. Only B
# crosses the band of 40 mph wind (42 mph gusts), at its mile-50 checkpoint.
# With 42,000 lb on board, 42 mph is Severe through load rule L3. Elsewhere the
# wind is 12, 14, 16, 18 mph in forecast hours 0, 1, 2, 3, with gusts 2 mph higher.


def test_routes_are_labelled_in_provider_order_with_their_length_and_time():
    plan = _plan()

    assert [route.id for route in plan.routes] == ["A", "B", "C"]
    assert [route.distance_mi for route in plan.routes] == pytest.approx([120, 110, 100])
    assert [route.duration_s for route in plan.routes] == pytest.approx([8_640, 7_920, 7_200])
    assert [route.traffic_delay_s for route in plan.routes] == [0, 60, 120]
    assert [route.arrive_at for route in plan.routes] == [
        NOW + timedelta(seconds=8_640),
        NOW + timedelta(seconds=7_920),
        NOW + timedelta(seconds=7_200),
    ]


def test_checkpoints_are_every_25_miles_plus_the_destination():
    plan = _plan()
    route_a, route_b, route_c = plan.routes

    assert [c.mile for c in route_a.checkpoints] == pytest.approx([0, 25, 50, 75, 100, 120])
    assert [c.mile for c in route_b.checkpoints] == pytest.approx([0, 25, 50, 75, 100, 110])
    assert [c.mile for c in route_c.checkpoints] == pytest.approx([0, 25, 50, 75, 100])
    for route in plan.routes:
        assert [c.index for c in route.checkpoints] == list(range(len(route.checkpoints)))
        assert (route.checkpoints[0].lat, route.checkpoints[0].lon) == (0.0, 0.0)
        assert (route.checkpoints[-1].lat, route.checkpoints[-1].lon) == (1.0, 1.0)


def test_only_route_b_has_a_severe_checkpoint_set_by_the_load_rule():
    plan = _plan()
    route_a, route_b, route_c = plan.routes

    assert [c.risk.level for c in route_a.checkpoints] == [LOW] * 6
    assert [c.risk.level for c in route_b.checkpoints] == [LOW, LOW, SEVERE, LOW, LOW, LOW]
    assert [c.risk.level for c in route_c.checkpoints] == [LOW] * 5
    in_band = route_b.checkpoints[2]
    assert (in_band.weather.wind_mph, in_band.weather.gust_mph) == (40.0, 42.0)
    assert in_band.risk.wind_level is SEVERE
    assert in_band.risk.load_rule == "L3"
    assert (in_band.lat, in_band.lon) == pytest.approx((50 / 110, 50 / 110), abs=1e-3)


def test_summaries_match_the_numbers_worked_out_by_hand():
    plan = _plan()
    route_a, route_b, route_c = plan.routes

    # B's Severe checkpoint at mile 50 stands for miles 37.5 to 62.5.
    assert route_b.summary.miles_by_level == pytest.approx(
        {"low": 85.0, "moderate": 0.0, "high": 0.0, "severe": 25.0, "no_travel": 0.0}
    )
    assert route_b.summary.average_risk == pytest.approx(3 * 25 / 110)
    assert route_b.summary.worst_level is SEVERE
    assert (route_b.summary.max_wind_mph, route_b.summary.max_gust_mph) == (40.0, 42.0)
    assert route_a.summary.miles_by_level["low"] == pytest.approx(120)
    assert route_c.summary.miles_by_level["low"] == pytest.approx(100)
    for route in (route_a, route_c):
        assert route.summary.average_risk == 0.0
        assert route.summary.worst_level is LOW
    # A arrives in forecast hour 3 (18 mph, gust 20); C in hour 2 (16 mph, gust 18).
    assert (route_a.summary.max_wind_mph, route_a.summary.max_gust_mph) == (18.0, 20.0)
    assert (route_c.summary.max_wind_mph, route_c.summary.max_gust_mph) == (16.0, 18.0)
    assert [route.summary.max_rain_in_hr for route in plan.routes] == [0.0, 0.0, 0.0]


def test_segments_follow_the_checkpoint_levels():
    plan = _plan()
    route_a, route_b, _ = plan.routes

    assert [(s.level, s.from_mi, s.to_mi) for s in route_b.segments] == [
        (LOW, 0.0, 37.5),
        (SEVERE, 37.5, 62.5),
        (LOW, 62.5, pytest.approx(110)),
    ]
    assert [(s.level, s.from_mi, s.to_mi) for s in route_a.segments] == [
        (LOW, 0.0, pytest.approx(120))
    ]
    # Coordinates are (longitude, latitude) and the pieces join end to end.
    assert route_b.segments[0].coordinates[0] == (0.0, 0.0)
    assert route_b.segments[-1].coordinates[-1] == pytest.approx((1.0, 1.0))
    for before, after in zip(route_b.segments, route_b.segments[1:], strict=False):
        assert before.coordinates[-1] == after.coordinates[0]


def test_the_fastest_of_the_two_clean_routes_is_recommended():
    plan = _plan()

    assert {route.id: route.rank for route in plan.routes} == {"C": 1, "A": 2, "B": 3}
    assert [route.recommended for route in plan.routes] == [False, False, True]
    recommendation = plan.recommendation
    assert recommendation.route_id == "C"
    assert recommendation.status == "ok"
    assert recommendation.decided_by == "duration"
    assert recommendation.headline == "Route C is recommended"
    assert recommendation.reasons == (
        "Severe miles: A 0, B 25, C 0",
        "High miles: A 0, B 0, C 0",
        "Average risk (0–4): A 0.00, B 0.68, C 0.00",
        "Travel time: A 2 h 24 min, B 2 h 12 min, C 2 h 00 min",
    )
    assert plan.warnings == ()
    assert plan.trip == _trip()


@pytest.mark.parametrize(
    ("load_lb", "level", "load_rule"),
    [(40_000, RiskLevel.HIGH, None), (40_001, RiskLevel.SEVERE, "L3")],
)
def test_the_load_weight_reaches_the_risk_rules(load_lb, level, load_rule):
    plan = _plan(_trip(load_lb=load_lb))

    in_band = plan.routes[1].checkpoints[2]
    assert in_band.risk.level is level
    assert in_band.risk.load_rule == load_rule
    assert plan.routes[1].summary.miles_by_level[level.value] == pytest.approx(25)


def test_every_route_adds_up():
    plan = _plan()

    for route in plan.routes:
        assert sum(route.summary.miles_by_level.values()) == pytest.approx(route.distance_mi)
        assert route.segments[0].from_mi == 0.0
        assert route.segments[-1].to_mi == pytest.approx(route.distance_mi)
        west, south, east, north = route.bbox
        assert (west, south, east, north) == (0.0, 0.0, 1.0, 1.0)


# ---- ETAs and the forecast hour ----


def test_etas_assume_continuous_driving_from_the_departure_to_the_arrival():
    plan = _plan()

    for route in plan.routes:
        etas = [checkpoint.eta for checkpoint in route.checkpoints]
        assert etas[0] == NOW
        assert etas[-1] == route.arrive_at
        assert etas == sorted(etas)
    # 50 mph: a checkpoint every 30 minutes.
    assert [c.eta for c in plan.routes[2].checkpoints] == [
        NOW + timedelta(minutes=30 * index) for index in range(5)
    ]


def test_etas_follow_the_progress_knots_of_the_route():
    # The first 50 miles take two hours, the last 50 take one.
    progress = (
        (0.0, 0.0),
        (miles_to_meters(50), 2 * 3600.0),
        (miles_to_meters(100), 3 * 3600.0),
    )
    road = _road(100, mph=100 / 3, progress=progress)

    plan = _plan(routes=_routes(road), weather=_calm)

    assert [c.eta - NOW for c in plan.routes[0].checkpoints] == [
        timedelta(hours=hours) for hours in (0, 1, 2, 2.5, 3)
    ]


@pytest.mark.parametrize(
    ("depart_at", "forecast_hours"),
    [
        # Leaving at 20:00, the checkpoints are reached at 20:00, 20:30, 21:00,
        # 21:30 and 22:00. An ETA on the hour keeps its hour; others round up.
        pytest.param(NOW, [0, 1, 1, 2, 2], id="leaving on the hour"),
        # Leaving at 20:10: 20:10, 20:40, 21:10, 21:40 and 22:10.
        pytest.param(NOW + timedelta(minutes=10), [1, 1, 2, 2, 3], id="leaving at ten past"),
        pytest.param(NOW + timedelta(seconds=1), [1, 1, 2, 2, 3], id="leaving a second past"),
    ],
)
def test_each_checkpoint_reads_the_forecast_hour_that_contains_its_eta(depart_at, forecast_hours):
    plan = _plan(_trip(depart_at=depart_at), routes=_routes(_road(100)), weather=_hour_stamped)

    assert [c.weather.wind_mph for c in plan.routes[0].checkpoints] == forecast_hours


def test_weather_is_asked_for_every_checkpoint_from_the_departure_hour_to_the_last_arrival():
    weather = _Recorded(fake_weather)

    plan = _plan(_trip(depart_at=NOW + timedelta(minutes=10)), weather=weather)

    ((points, start, end),) = weather.calls
    checkpoints = [c for route in plan.routes for c in route.checkpoints]
    assert points == [(c.lat, c.lon) for c in checkpoints]
    assert len(points) == 17
    assert start == NOW
    # Route A arrives last, at 22:34: the hour that holds it is stamped 23:00.
    assert end == NOW + 3 * HOUR


# ---- sampling interval ----


def test_three_1500_mile_routes_asked_at_10_miles_are_sampled_every_25():
    roads = [_road(1_500, lat=index, mph=60) for index in range(3)]

    plan = _plan(_trip(interval_mi=10), routes=_routes(*roads), weather=_calm)

    sampling = plan.sampling
    assert (sampling.requested_interval_mi, sampling.interval_mi) == (10, 25)
    assert sampling.adjusted is True
    assert sampling.total_route_mi == pytest.approx(4_500)
    assert sampling_reason(sampling) == (
        "This trip's route options total 4,500 miles, so weather is sampled every 25 miles "
        "instead of 10. The free weather service limits how many points one trip can use."
    )
    # The notice is in ``sampling``; it is not repeated as a warning.
    assert plan.warnings == ()
    # Every route uses the stepped-up interval.
    for route in plan.routes:
        assert len(route.checkpoints) == 61
        assert route.checkpoints[1].mile == 25


def test_a_single_1500_mile_route_keeps_10_mile_sampling():
    plan = _plan(_trip(interval_mi=10), routes=_routes(_road(1_500, mph=60)), weather=_calm)

    assert (plan.sampling.interval_mi, plan.sampling.adjusted) == (10, False)
    assert sampling_reason(plan.sampling) is None
    assert len(plan.routes[0].checkpoints) == 151


@pytest.mark.parametrize("interval_mi", [10, 25, 50])
def test_the_requested_interval_is_used_when_it_fits(interval_mi):
    plan = _plan(_trip(interval_mi=interval_mi))

    assert plan.sampling.interval_mi == interval_mi
    assert plan.sampling.adjusted is False
    assert plan.routes[2].checkpoints[1].mile == interval_mi


def test_a_route_shorter_than_the_interval_has_two_checkpoints():
    plan = _plan(_trip(interval_mi=50), routes=_routes(_road(8)), weather=_calm)

    assert [c.mile for c in plan.routes[0].checkpoints] == pytest.approx([0, 8])


# ---- fewer than three routes ----


def test_three_routes_give_no_warning():
    assert _plan().warnings == ()


def test_two_routes_give_the_distinct_routes_warning():
    plan = _plan(routes=_routes(_road(100), _road(120, lat=1.0)), weather=_calm)

    assert [route.id for route in plan.routes] == ["A", "B"]
    assert plan.warnings == ("Only 2 distinct route(s) were found for this trip.",)
    assert plan.recommendation.route_id == "A"
    assert plan.recommendation.decided_by == "duration"


def test_one_route_gives_the_warning_and_is_the_only_route():
    plan = _plan(routes=_routes(_road(100)), weather=_calm)

    assert plan.warnings == ("Only 1 distinct route(s) were found for this trip.",)
    assert plan.recommendation.decided_by == "only_route"
    assert (plan.routes[0].rank, plan.routes[0].recommended) == (1, True)


def test_at_most_three_routes_are_planned():
    roads = [_road(100 + 10 * index, lat=index) for index in range(5)]

    plan = _plan(routes=_routes(*roads), weather=_calm)

    assert [route.id for route in plan.routes] == ["A", "B", "C"]
    assert [route.distance_mi for route in plan.routes] == pytest.approx([100, 110, 120])


# ---- errors: a plan is complete or it is an error ----


@pytest.mark.parametrize(
    "error",
    [
        PlannerError("routing_unavailable"),
        PlannerError("routing_rate_limited", retry_after_s=60),
        PlannerError("no_route_found"),
        PlannerError("upstream_timeout"),
    ],
    ids=lambda error: error.code,
)
def test_a_routing_error_is_raised_unchanged_and_no_weather_is_fetched(error):
    weather = _Recorded(fake_weather)

    with pytest.raises(PlannerError) as raised:
        _plan(routes=raising(error), weather=weather)

    assert raised.value is error
    assert weather.calls == []


@pytest.mark.parametrize(
    "error",
    [
        PlannerError("weather_unavailable"),
        PlannerError("weather_rate_limited", retry_after_s=40),
        PlannerError("upstream_timeout"),
    ],
    ids=lambda error: error.code,
)
def test_a_weather_error_is_raised_unchanged(error):
    with pytest.raises(PlannerError) as raised:
        _plan(weather=raising(error))

    assert raised.value is error


def test_no_routes_is_no_route_found():
    with pytest.raises(PlannerError) as raised:
        _plan(routes=_routes())

    assert raised.value.code == "no_route_found"


def test_a_checkpoint_without_a_forecast_fails_the_whole_plan():
    def patchy(points, start, end):
        forecast = fake_weather(points, start, end)
        del forecast[(1.0, 1.0)]  # the destination
        return forecast

    with pytest.raises(PlannerError) as raised:
        _plan(weather=patchy)

    assert raised.value.code == "weather_unavailable"


def test_a_forecast_that_ends_before_the_arrival_fails_the_whole_plan():
    def cut_short(points, start, end):
        return fake_weather(points, start, end - HOUR)

    with pytest.raises(PlannerError) as raised:
        _plan(weather=cut_short)

    assert raised.value.code == "weather_unavailable"


def test_a_forecast_without_any_wind_value_fails_the_whole_plan():
    def windless(points, start, end):
        hours = int((end - start).total_seconds() // 3600) + 1
        times = tuple(start + HOUR * index for index in range(hours))
        nothing, calm = (None,) * hours, (0.0,) * hours
        series = HourlySeries(times, nothing, nothing, calm, calm)
        return {weather_key(point): series for point in points}

    with pytest.raises(PlannerError) as raised:
        _plan(weather=windless)

    assert raised.value.code == "weather_unavailable"


def test_a_route_over_96_hours_is_route_too_long():
    weather = _Recorded(_calm)

    with pytest.raises(PlannerError) as raised:
        _plan(routes=_routes(_road(100), _road(970, lat=1.0, mph=10)), weather=weather)

    assert raised.value.code == "route_too_long"
    assert weather.calls == []


def test_routes_too_long_to_sample_even_every_50_miles_are_route_too_long():
    # 81 hours each, so only the distance is over the limit.
    roads = [_road(6_500, lat=index, mph=80) for index in range(3)]

    with pytest.raises(PlannerError) as raised:
        _plan(_trip(interval_mi=10), routes=_routes(*roads), weather=_calm)

    assert raised.value.code == "route_too_long"


# ---- heatmap block ----


@pytest.mark.parametrize("minutes_past", [0, 10, 59])
def test_heatmap_starts_at_the_departure_floored_to_the_hour(minutes_past):
    plan = _plan(_trip(depart_at=NOW + timedelta(minutes=minutes_past)))

    assert plan.heatmap.start == NOW
    assert plan.heatmap.hours == 48


def test_heatmap_grid_covers_the_routes_with_at_most_150_cells():
    plan = _plan()

    assert 1 <= len(plan.heatmap.points) <= HEATMAP_MAX_CELLS == 150
    assert plan.heatmap.cell_size_m >= 8_000
    lats = [lat for lat, _ in plan.heatmap.points]
    lons = [lon for _, lon in plan.heatmap.points]
    # The routes run from (0, 0) to (1, 1); the corridor reaches about 30 miles around them.
    assert min(lats) < 0.0 < 1.0 < max(lats)
    assert min(lons) < 0.0 < 1.0 < max(lons)
    assert all(-0.6 < lat < 1.6 and -0.6 < lon < 1.6 for lat, lon in plan.heatmap.points)


def test_the_largest_plan_and_its_heatmap_stay_within_600_weather_points():
    # 360 intervals on three routes is at most 363 checkpoints, and the heatmap adds 150.
    roads = [_road(1_200, lat=2 * index, mph=60) for index in range(3)]

    plan = _plan(_trip(interval_mi=10), routes=_routes(*roads), weather=_calm)

    checkpoints = sum(len(route.checkpoints) for route in plan.routes)
    assert checkpoints == 363
    assert checkpoints + len(plan.heatmap.points) <= 363 + HEATMAP_MAX_CELLS < 600


# ---- timings ----


# ---- the two steps of a plan ----


def test_found_routes_are_previewed_before_any_weather_is_asked_for():
    found = find_routes(_trip(interval_mi=25), now=NOW, fetch_routes=fake_routes)

    preview = found.preview()

    assert [route.id for route in preview.routes] == ["A", "B", "C"]
    assert [round(route.distance_mi) for route in preview.routes] == [120, 110, 100]
    assert [route.duration_s for route in preview.routes] == pytest.approx([8_640, 7_920, 7_200])
    # Checkpoints at 0, 25, 50, 75 and 100 miles and at each destination.
    assert preview.checkpoints == 6 + 6 + 5
    assert preview.forecast_start == floor_hour(_trip().depart_at)


def test_a_preview_draws_the_lines_and_names_the_plan_then_gives_its_routes():
    found = find_routes(_trip(), now=NOW, fetch_routes=fake_routes)
    preview = found.preview()

    plan = finish_plan(found, fetch_hourly=fake_weather)

    by_id = {route.id: route for route in plan.routes}
    for route in preview.routes:
        final = by_id[route.id]
        assert route.distance_mi == final.distance_mi
        assert route.duration_s == final.duration_s
        assert route.bbox == final.bbox
        # The plan's coloured segments follow the previewed line end to end.
        drawn = [segment.coordinates for segment in final.segments]
        assert drawn[0][0] == pytest.approx(route.line[0][::-1])
        assert drawn[-1][-1] == pytest.approx(route.line[-1][::-1])


def test_a_plan_is_its_two_steps_one_after_the_other():
    stepwise = finish_plan(
        find_routes(_trip(), now=NOW, fetch_routes=fake_routes), fetch_hourly=fake_weather
    )

    whole = _plan()

    assert (whole.routes, whole.recommendation, whole.heatmap, whole.sampling) == (
        stepwise.routes,
        stepwise.recommendation,
        stepwise.heatmap,
        stepwise.sampling,
    )


def test_finding_routes_fails_before_the_preview_when_there_are_none():
    with pytest.raises(PlannerError) as failure:
        find_routes(_trip(), now=NOW, fetch_routes=lambda *args, **kwargs: [])

    assert failure.value.code == "no_route_found"


def test_preparing_asks_the_routing_service_for_the_trip_and_nothing_else():
    asked = []

    def routes(origin, destination, depart_at, load_lb, *, now):
        asked.append((origin, destination, depart_at, load_lb, now))
        return fake_routes(origin, destination, depart_at, load_lb)

    trip = _trip()
    prepare_routes(trip, now=NOW, fetch_routes=routes)

    assert asked == [(trip.origin, trip.destination, trip.depart_at, trip.load_lb, NOW)]


def test_timings_separate_the_providers_from_our_own_computing(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(plan_trip_module, "time", SimpleNamespace(perf_counter=lambda: clock.now))

    def slow_routes(*args, **kwargs):
        clock.now += 2.0
        return fake_routes(*args, **kwargs)

    def slow_weather(points, start, end):
        clock.now += 3.0
        return fake_weather(points, start, end)

    timings = _plan(routes=slow_routes, weather=slow_weather).timings

    assert timings.routes_ms == pytest.approx(2_000)
    assert timings.weather_ms == pytest.approx(3_000)
    # Nothing else moved the clock, so no provider time is counted as computing.
    assert timings.compute_ms == pytest.approx(0, abs=1e-6)


def test_timings_are_reported_for_every_plan():
    timings = _plan().timings

    assert timings.routes_ms >= 0
    assert timings.weather_ms >= 0
    assert timings.compute_ms > 0


def _long_road(lat: float, miles: float = 3_000, count: int = 40_000) -> RawRoute:
    """Return a gently curving road of ``count`` points across the continent."""
    degrees = miles / (69.093 * math.cos(math.radians(lat)))
    points = tuple(
        (
            lat + 1.5 * math.sin(3 * math.pi * step / (count - 1)),
            -122.0 + degrees * step / (count - 1),
        )
        for step in range(count)
    )
    length_m = miles_to_meters(miles)
    duration_s = miles / 50 * 3600
    return RawRoute(points, length_m, duration_s, 0, ((0.0, 0.0), (length_m, duration_s)))


def test_computing_a_plan_for_three_3000_mile_routes_takes_under_1_5_seconds():
    roads = [_long_road(32.0 + 4 * index) for index in range(3)]
    assert all(len(road.points) == 40_000 for road in roads)

    plan = _plan(routes=_routes(*roads), weather=_calm)

    assert [len(route.checkpoints) for route in plan.routes] == [121, 121, 121]
    assert plan.sampling.interval_mi == 25
    assert 1 <= len(plan.heatmap.points) <= HEATMAP_MAX_CELLS
    # Everything except the two fakes: sampling, risk, simplifying, segments, the grid.
    assert plan.timings.compute_ms < 1_500
