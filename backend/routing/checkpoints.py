from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from routing.geo import LonLat, distance_miles, interpolate
from routing.mapbox import DrivingRoute

END_GAP_MILES = 0.5


@dataclass(frozen=True)
class CheckpointStop:
    checkpoint_id: str
    distance_miles: float
    longitude: float
    latitude: float
    eta: datetime


@dataclass(frozen=True)
class _Span:
    start: LonLat
    end: LonLat
    miles: float
    seconds: float


def checkpoint_distances(total_miles: float, interval_miles: int) -> list[float]:
    if interval_miles <= 0:
        raise ValueError("Checkpoint interval must be positive.")
    if total_miles <= 0:
        return [0.0]

    distances = [0.0]
    marker = float(interval_miles)
    while marker < total_miles - END_GAP_MILES:
        distances.append(marker)
        marker += interval_miles
    distances.append(total_miles)
    return distances


def build_checkpoints(
    route: DrivingRoute,
    interval_miles: int,
    departure: datetime,
) -> list[CheckpointStop]:
    departure = _aware(departure)
    spans = _spans(route)
    total_miles = route.distance_miles if route.distance_miles > 0 else _span_miles(spans)
    distances = checkpoint_distances(total_miles, interval_miles)
    stops: list[CheckpointStop] = []
    for index, miles in enumerate(distances):
        point, elapsed = _locate(spans, miles)
        eta = departure + timedelta(seconds=elapsed)
        if index == len(distances) - 1:
            eta = departure + timedelta(seconds=route.duration_seconds)
        stops.append(
            CheckpointStop(
                checkpoint_id=f"{route.route_id}-{index}",
                distance_miles=_round_to(miles, 1),
                longitude=point.longitude,
                latitude=point.latitude,
                eta=eta,
            )
        )
    return stops


def _spans(route: DrivingRoute) -> list[_Span]:
    points = route.geometry
    if len(points) < 2:
        return []

    segment_count = len(points) - 1
    aligned = (
        len(route.segment_miles) == segment_count and len(route.segment_seconds) == segment_count
    )
    if aligned:
        lengths = list(route.segment_miles)
        seconds = list(route.segment_seconds)
    else:
        lengths = [distance_miles(points[index], points[index + 1]) for index in range(segment_count)]
        total = sum(lengths)
        if total <= 0:
            seconds = [0.0] * segment_count
        else:
            seconds = [route.duration_seconds * length / total for length in lengths]

    lengths = _fit(lengths, route.distance_miles)
    seconds = _fit(seconds, route.duration_seconds)

    return [
        _Span(points[index], points[index + 1], lengths[index], seconds[index])
        for index in range(segment_count)
    ]


def _fit(values: list[float], total: float) -> list[float]:
    current = sum(values)
    if current <= 0 or total <= 0:
        return values
    scale = total / current
    return [value * scale for value in values]


def _locate(spans: list[_Span], target_miles: float) -> tuple[LonLat, float]:
    if not spans:
        raise ValueError("A route needs at least two coordinates.")
    if target_miles <= 0:
        return spans[0].start, 0.0

    walked_miles = 0.0
    walked_seconds = 0.0
    for span in spans:
        if span.miles <= 0:
            walked_seconds += span.seconds
            continue
        if walked_miles + span.miles >= target_miles:
            ratio = min(1.0, (target_miles - walked_miles) / span.miles)
            point = interpolate(span.start, span.end, ratio)
            return point, walked_seconds + span.seconds * ratio
        walked_miles += span.miles
        walked_seconds += span.seconds
    return spans[-1].end, walked_seconds


def _span_miles(spans: list[_Span]) -> float:
    return sum(span.miles for span in spans)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _round_to(value: float, places: int) -> float:
    quant = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP))
