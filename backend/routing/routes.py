from dataclasses import dataclass
from datetime import datetime

from routing.geo import (
    LonLat,
    destination,
    initial_bearing,
    overlaps_too_much,
    path_miles,
    point_at_miles,
    sample_points,
)
from routing.mapbox import DrivingRoute, MapboxClient, NoRoute, Place, renumber

DETOUR_MILES = 20
ROUTE_LIMIT = 3


@dataclass(frozen=True)
class RouteSet:
    origin: Place
    destination: Place
    routes: list[DrivingRoute]
    warnings: list[str]


def select_distinct(routes: list[DrivingRoute]) -> list[DrivingRoute]:
    chosen: list[DrivingRoute] = []
    chosen_samples: list[list[LonLat]] = []
    for route in routes:
        samples = sample_points(route.geometry)
        if any(overlaps_too_much(samples, existing) for existing in chosen_samples):
            continue
        chosen.append(route)
        chosen_samples.append(samples)
        if len(chosen) == ROUTE_LIMIT:
            break
    return chosen


def find_routes(
    origin: str,
    destination: str,
    depart_at: datetime,
    client: MapboxClient,
) -> RouteSet:
    origin_place = client.geocode(origin, role="origin")
    destination_place = client.geocode(destination, role="destination")
    endpoints = [origin_place.point, destination_place.point]
    try:
        primary = client.directions(endpoints, depart_at, alternatives=True)
    except NoRoute:
        primary = []

    chosen = select_distinct(primary)
    if chosen and len(chosen) < ROUTE_LIMIT:
        for via in detour_points(chosen[0].geometry):
            if len(chosen) >= ROUTE_LIMIT:
                break
            try:
                detour = client.directions(
                    [endpoints[0], via, endpoints[1]],
                    depart_at,
                    alternatives=False,
                )
            except NoRoute:
                continue
            chosen = select_distinct([*chosen, *detour])

    if not chosen:
        raise NoRoute("No route was found between those places.")

    warnings: list[str] = []
    if len(chosen) == 1:
        warnings.append("Only 1 distinct route was found.")
    elif len(chosen) < ROUTE_LIMIT:
        warnings.append(f"Only {len(chosen)} distinct routes were found.")

    return RouteSet(
        origin=origin_place,
        destination=destination_place,
        routes=renumber(chosen[:ROUTE_LIMIT]),
        warnings=warnings,
    )


def detour_points(geometry: tuple[LonLat, ...]) -> tuple[LonLat, LonLat]:
    total = path_miles(geometry)
    mid = point_at_miles(geometry, total / 2)
    before = point_at_miles(geometry, max(0.0, total / 2 - 1))
    after = point_at_miles(geometry, min(total, total / 2 + 1))
    bearing = initial_bearing(before, after)
    return (
        destination(mid, bearing + 90, DETOUR_MILES),
        destination(mid, bearing - 90, DETOUR_MILES),
    )
