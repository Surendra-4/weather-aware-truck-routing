"""Miles by risk level, average risk, and the coloured segments drawn on the map."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Sequence

from .checkpoints import line_scale, positions_at_miles
from .constants import METERS_PER_MILE
from .geo import Point
from .models import Checkpoint, RiskLevel, RouteSummary, Segment
from .units import meters_to_miles


def stretches(checkpoints: Sequence[Checkpoint], distance_mi: float) -> list[tuple[float, float]]:
    """Return the (start mile, end mile) of road each checkpoint stands for.

    A checkpoint owns the road from halfway to the previous checkpoint to
    halfway to the next one. The first stretch starts at mile 0 and the last
    ends at the destination, so the stretches add up to the route's length.
    """
    result = []
    last = len(checkpoints) - 1
    for i, checkpoint in enumerate(checkpoints):
        start = 0.0 if i == 0 else (checkpoints[i - 1].mile + checkpoint.mile) / 2
        end = distance_mi if i == last else (checkpoint.mile + checkpoints[i + 1].mile) / 2
        result.append((start, max(start, end)))
    return result


def summarize_checkpoints(checkpoints: Sequence[Checkpoint], distance_mi: float) -> RouteSummary:
    """Return miles by level, average risk, worst level and the largest weather values.

    Average risk is the level score (0 for Low to 4 for No Travel) weighted by
    the miles each checkpoint stands for.
    """
    miles = {level.value: 0.0 for level in RiskLevel}
    weighted = 0.0
    for checkpoint, (start, end) in zip(
        checkpoints, stretches(checkpoints, distance_mi), strict=True
    ):
        miles[checkpoint.risk.level.value] += end - start
        weighted += checkpoint.risk.level.score * (end - start)
    return RouteSummary(
        miles_by_level=miles,
        average_risk=weighted / distance_mi if distance_mi else 0.0,
        worst_level=max((c.risk.level for c in checkpoints), default=RiskLevel.LOW),
        max_wind_mph=max((c.weather.wind_mph for c in checkpoints), default=0.0),
        max_gust_mph=max((c.weather.gust_mph for c in checkpoints), default=0.0),
        max_rain_in_hr=max((c.weather.rain_in_hr for c in checkpoints), default=0.0),
        max_snow_in_hr=max((c.weather.snow_in_hr for c in checkpoints), default=0.0),
    )


def build_segments(
    points: Sequence[Point],
    cumulative: Sequence[float],
    length_m: float,
    kept: Sequence[int],
    checkpoints: Sequence[Checkpoint],
) -> tuple[Segment, ...]:
    """Return the route as coloured segments, one per run of equal risk level.

    ``length_m`` is the route's length as the routing service reports it, and
    ``kept`` holds the indices of the simplified geometry. A segment's line is
    the exact position at its start mile, the simplified points that lie
    strictly inside it, and the exact position at its end mile. Neighbouring
    segments therefore share their boundary point and join without a gap.
    Coordinates are (longitude, latitude).
    """
    # The mile each kept point stands at, in the routing service's miles.
    to_miles = 1 / (METERS_PER_MILE * line_scale(cumulative, length_m))
    kept_miles = [cumulative[i] * to_miles for i in kept]

    # Merge neighbouring stretches that share a level.
    runs: list[tuple[RiskLevel, float, float]] = []
    for checkpoint, (start, end) in zip(
        checkpoints, stretches(checkpoints, meters_to_miles(length_m)), strict=True
    ):
        level = checkpoint.risk.level
        if runs and runs[-1][0] == level:
            runs[-1] = (level, runs[-1][1], end)
        else:
            runs.append((level, start, end))

    # A simplified point that sits on a boundary (within rounding) is not
    # "inside": the exact boundary position is already added on each side.
    edge = 1e-6
    segments = []
    for level, start, end in runs:
        first = bisect_right(kept_miles, start + edge)
        last = bisect_left(kept_miles, end - edge)
        from_point, to_point = positions_at_miles(points, cumulative, length_m, (start, end))
        line = (from_point, *(points[i] for i in kept[first:last]), to_point)
        segments.append(Segment(level, start, end, tuple((lon, lat) for lat, lon in line)))
    return tuple(segments)
