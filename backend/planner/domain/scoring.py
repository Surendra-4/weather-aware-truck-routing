"""Route segment and risk summary aggregation."""

from __future__ import annotations

from .geo import cumulative_distances, position_at_distance, simplify_indices
from .models import Checkpoint, RawRoute, RiskLevel, RouteSummary, Segment


def summarize_checkpoints(
    checkpoints: tuple[Checkpoint, ...] | list[Checkpoint], distance_mi: float
) -> RouteSummary:
    """Compute stretch-weighted risk totals and weather maxima."""
    checkpoints = tuple(checkpoints)
    miles = {level.value: 0.0 for level in RiskLevel}
    weighted = 0.0
    for i, checkpoint in enumerate(checkpoints):
        start = 0 if i == 0 else (checkpoints[i - 1].mile + checkpoint.mile) / 2
        end = (
            distance_mi
            if i == len(checkpoints) - 1
            else (checkpoint.mile + checkpoints[i + 1].mile) / 2
        )
        stretch = max(0.0, end - start)
        miles[checkpoint.risk.level.value] += stretch
        weighted += checkpoint.risk.level.score * stretch
    return RouteSummary(
        miles_by_level=miles,
        average_risk=weighted / distance_mi if distance_mi else 0,
        worst_level=max((c.risk.level for c in checkpoints), default=RiskLevel.LOW),
        max_wind_mph=max((c.weather.wind_mph for c in checkpoints), default=0),
        max_gust_mph=max((c.weather.gust_mph for c in checkpoints), default=0),
        max_rain_in_hr=max((c.weather.rain_in_hr for c in checkpoints), default=0),
        max_snow_in_hr=max((c.weather.snow_in_hr for c in checkpoints), default=0),
    )


def build_segments(
    route: RawRoute, checkpoints: tuple[Checkpoint, ...], distance_mi: float
) -> tuple[Segment, ...]:
    """Merge checkpoint stretches into level-coloured geometry segments."""
    cumulative = cumulative_distances(route.points)
    scale = route.length_m / cumulative[-1] if cumulative[-1] else 1
    kept = simplify_indices(list(route.points), 20)
    simplified_miles = [cumulative[i] * scale / 1609.344 for i in kept]
    segments: list[Segment] = []
    for i, checkpoint in enumerate(checkpoints):
        start = 0 if i == 0 else (checkpoints[i - 1].mile + checkpoint.mile) / 2
        end = (
            distance_mi
            if i == len(checkpoints) - 1
            else (checkpoint.mile + checkpoints[i + 1].mile) / 2
        )
        level = checkpoint.risk.level
        coords = [position_at_distance(route.points, cumulative, start * 1609.344 / scale)]
        coords.extend(
            route.points[index]
            for index, mile in zip(kept, simplified_miles, strict=False)
            if start < mile < end
        )
        coords.append(position_at_distance(route.points, cumulative, end * 1609.344 / scale))
        as_lon_lat = tuple((lon, lat) for lat, lon in coords)
        if segments and segments[-1].level == level:
            previous = segments[-1]
            segments[-1] = Segment(
                level, previous.from_mi, end, previous.coordinates[:-1] + as_lon_lat
            )
        else:
            segments.append(Segment(level, start, end, as_lon_lat))
    return tuple(segments)


score_route = summarize_checkpoints
