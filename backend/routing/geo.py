import math
from dataclasses import dataclass

from geopy.distance import geodesic
from geopy.point import Point

EARTH_MILES = 3958.7613
SAMPLE_STEP_MILES = 1.0
NEAR_MILES = 1.0
OVERLAP_LIMIT = 0.9


@dataclass(frozen=True)
class LonLat:
    longitude: float
    latitude: float


def distance_miles(start: LonLat, end: LonLat) -> float:
    latitude_delta = math.radians(end.latitude - start.latitude)
    longitude_delta = math.radians(end.longitude - start.longitude)
    start_lat = math.radians(start.latitude)
    end_lat = math.radians(end.latitude)
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(start_lat) * math.cos(end_lat) * math.sin(longitude_delta / 2) ** 2
    )
    return 2 * EARTH_MILES * math.asin(min(1.0, math.sqrt(haversine)))


def path_miles(points: tuple[LonLat, ...] | list[LonLat]) -> float:
    return sum(distance_miles(points[index - 1], points[index]) for index in range(1, len(points)))


def initial_bearing(start: LonLat, end: LonLat) -> float:
    lat1 = math.radians(start.latitude)
    lat2 = math.radians(end.latitude)
    delta_lon = math.radians(end.longitude - start.longitude)
    east = math.sin(delta_lon) * math.cos(lat2)
    north = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(delta_lon)
    return (math.degrees(math.atan2(east, north)) + 360) % 360


def destination(start: LonLat, bearing_deg: float, miles: float) -> LonLat:
    point = geodesic(miles=miles).destination(Point(start.latitude, start.longitude), bearing_deg)
    return LonLat(longitude=float(point.longitude), latitude=float(point.latitude))


def interpolate(start: LonLat, end: LonLat, ratio: float) -> LonLat:
    return LonLat(
        longitude=start.longitude + (end.longitude - start.longitude) * ratio,
        latitude=start.latitude + (end.latitude - start.latitude) * ratio,
    )


def point_at_miles(points: tuple[LonLat, ...] | list[LonLat], miles: float) -> LonLat:
    if not points:
        raise ValueError("A route needs at least one coordinate.")
    if len(points) == 1 or miles <= 0:
        return points[0]

    walked = 0.0
    for index in range(1, len(points)):
        start = points[index - 1]
        end = points[index]
        span = distance_miles(start, end)
        if walked + span >= miles or index == len(points) - 1:
            ratio = 0 if span == 0 else min(1.0, (miles - walked) / span)
            return interpolate(start, end, ratio)
        walked += span
    return points[-1]


def sample_points(points: tuple[LonLat, ...] | list[LonLat], step_miles: float = SAMPLE_STEP_MILES) -> list[LonLat]:
    if not points:
        return []
    total = path_miles(points)
    if total == 0:
        return [points[0]]

    sampled = [points[0]]
    miles = step_miles
    while miles < total:
        sampled.append(point_at_miles(points, miles))
        miles += step_miles
    sampled.append(points[-1])
    return sampled


def overlap_fraction(candidate: list[LonLat], other: list[LonLat], near_miles: float = NEAR_MILES) -> float:
    if not candidate or not other:
        return 0.0
    near = 0
    for point in candidate:
        if any(distance_miles(point, place) <= near_miles for place in other):
            near += 1
    return near / len(candidate)


def overlaps_too_much(candidate: list[LonLat], other: list[LonLat]) -> bool:
    shared = max(overlap_fraction(candidate, other), overlap_fraction(other, candidate))
    return shared > OVERLAP_LIMIT
