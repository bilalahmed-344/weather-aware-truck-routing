import json
from datetime import UTC, datetime, timedelta
from itertools import combinations
from pathlib import Path

import httpx
import pytest

from routing.geo import LonLat, distance_miles, overlap_fraction, overlaps_too_much
from routing.mapbox import (
    TRUCK_HEIGHT_M,
    TRUCK_WIDTH_M,
    DrivingRoute,
    MapboxClient,
    MapboxError,
    NoRoute,
    _depart_at_param,
    client_from_env,
)
from routing.routes import find_routes, select_distinct


def line(latitude: float, start_lon: float, end_lon: float, count: int = 40) -> tuple[LonLat, ...]:
    return tuple(
        LonLat(start_lon + (end_lon - start_lon) * (index / (count - 1)), latitude)
        for index in range(count)
    )


def route(label: str, geometry: tuple[LonLat, ...]) -> DrivingRoute:
    return DrivingRoute(
        route_id="",
        label=label,
        distance_miles=100,
        duration_seconds=3600,
        geometry=geometry,
    )


def geocode_body(longitude: float, latitude: float, name: str) -> dict:
    return {
        "features": [
            {
                "geometry": {"coordinates": [longitude, latitude]},
                "properties": {"full_address": name},
            }
        ]
    }


def directions_body(lines: list[tuple[LonLat, ...]], summaries: list[str]) -> dict:
    routes = []
    for geometry, summary in zip(lines, summaries, strict=True):
        coordinates = [[point.longitude, point.latitude] for point in geometry]
        routes.append(
            {
                "distance": 160934.4,
                "duration": 7200,
                "geometry": {"type": "LineString", "coordinates": coordinates},
                "legs": [
                    {
                        "summary": summary,
                        "annotation": {"distance": [1000, 500], "duration": [40, 20]},
                    }
                ],
            }
        )
    return {"code": "Ok", "routes": routes}


class MapboxCalls:
    def __init__(self, primary: dict, detour: dict | None = None, detour_status: int = 200):
        self.primary = primary
        self.detour = detour
        self.detour_status = detour_status
        self.urls: list[httpx.URL] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(request.url)
        path = request.url.path
        if path.endswith("/forward"):
            query = request.url.params["q"]
            if query == "Chicago, IL":
                return httpx.Response(200, json=geocode_body(-87.6298, 41.8781, "Chicago, Illinois"))
            if query == "Detroit, MI":
                return httpx.Response(200, json=geocode_body(-83.0458, 42.3314, "Detroit, Michigan"))
            return httpx.Response(200, json={"features": []})
        coordinate_pairs = path.split("/")[-1].count("%3B") + path.split("/")[-1].count(";")
        if coordinate_pairs >= 2:
            if self.detour_status >= 400:
                return httpx.Response(self.detour_status, json={"code": "NoRoute", "message": "No route"})
            return httpx.Response(200, json=self.detour or {"code": "NoRoute", "routes": []})
        return httpx.Response(200, json=self.primary)


def test_chicago_to_detroit_is_about_240_miles():
    miles = distance_miles(LonLat(-87.6298, 41.8781), LonLat(-83.0458, 42.3314))

    assert 230 < miles < 245


def test_overlap_drops_only_routes_sharing_more_than_90_percent():
    on_the_line = [LonLat(0, 0)]
    at_the_limit = [LonLat(0, 0)] * 9 + [LonLat(5, 5)]
    over_the_limit = [LonLat(0, 0)] * 10 + [LonLat(5, 5)]

    assert overlap_fraction(at_the_limit, on_the_line) == 0.9
    assert overlaps_too_much(at_the_limit, at_the_limit) is True
    assert overlap_fraction(over_the_limit, on_the_line) > 0.9


def test_select_distinct_keeps_a_parallel_route_and_drops_a_copy():
    main = line(42.2, -88, -83)
    copy = line(42.2, -88, -83)
    south = line(40.4, -88, -83)
    chosen = select_distinct(
        [
            route("I 94", main),
            route("I 94 copy", copy),
            route("I 80", south),
        ]
    )

    assert [item.label for item in chosen] == ["I 94", "I 80"]


def test_a_route_that_contains_another_is_not_distinct():
    direct = line(42.2, -88, -86)
    longer = line(42.2, -88, -83)
    chosen = select_distinct([route("I 5", direct), route("I 5 with a jog", longer)])

    assert [item.label for item in chosen] == ["I 5"]


def test_directions_request_uses_traffic_and_truck_size():
    calls = MapboxCalls(directions_body([line(42, -88, -83)], ["I 94"]))
    departure = datetime(2026, 12, 9, 16, 0, tzinfo=UTC)

    with MapboxClient("test-token", transport=httpx.MockTransport(calls.handler)) as client:
        found = find_routes("Chicago, IL", "Detroit, MI", departure, client)

    directions = next(url for url in calls.urls if "directions" in url.path)
    assert "/directions/v5/mapbox/driving-traffic/" in directions.path
    assert directions.params["alternatives"] == "true"
    assert directions.params["geometries"] == "geojson"
    assert directions.params["overview"] == "full"
    assert directions.params["annotations"] == "distance,duration"
    assert directions.params["depart_at"] == "2026-12-09T16:00:00Z"
    assert directions.params["max_height"] == str(TRUCK_HEIGHT_M)
    assert directions.params["max_width"] == str(TRUCK_WIDTH_M)
    assert "access_token" in directions.params
    route = found.routes[0]
    assert route.route_id == "route-1"
    assert route.label == "I 94"
    assert route.geometry[0] == LonLat(-88, 42)
    assert route.distance_miles == pytest.approx(100, abs=0.1)
    assert route.duration_seconds == 7200
    assert route.segment_miles == pytest.approx((1000 / 1609.344, 500 / 1609.344))
    assert route.segment_seconds == (40, 20)
    assert found.warnings == ["Only 1 distinct route was found."]


def test_a_missing_alternative_adds_a_detour_without_crashing_when_none_exists():
    main = line(42.2, -88, -83)
    calls = MapboxCalls(directions_body([main], ["I 94"]), detour_status=200)
    calls.detour = {"code": "NoRoute", "routes": [], "message": "No route"}
    departure = datetime.now(UTC) + timedelta(hours=2)

    with MapboxClient("test-token", transport=httpx.MockTransport(calls.handler)) as client:
        found = find_routes("Chicago, IL", "Detroit, MI", departure, client)

    direction_calls = [url for url in calls.urls if "directions" in url.path]
    assert len(direction_calls) == 3
    assert direction_calls[1].params["alternatives"] == "false"
    assert direction_calls[1].path.count("%3B") + direction_calls[1].path.count(";") == 2
    assert [item.route_id for item in found.routes] == ["route-1"]
    assert found.warnings == ["Only 1 distinct route was found."]


def test_detour_is_kept_when_it_is_distinct():
    main = line(42.2, -88, -83)
    south = line(40.4, -87, -84)
    calls = MapboxCalls(
        directions_body([main, main], ["I 94", "I 94"]),
        directions_body([south], ["US 30"]),
    )
    departure = datetime.now(UTC) + timedelta(hours=1)

    with MapboxClient("test-token", transport=httpx.MockTransport(calls.handler)) as client:
        found = find_routes("Chicago, IL", "Detroit, MI", departure, client)

    assert [item.label for item in found.routes] == ["I 94", "US 30"]
    assert found.warnings == ["Only 2 distinct routes were found."]
    assert len([url for url in calls.urls if "directions" in url.path]) == 3


def test_three_mapbox_routes_skip_the_detour():
    routes = [
        line(42.2, -88, -83),
        line(41.3, -88, -83),
        line(40.4, -88, -83),
    ]
    calls = MapboxCalls(directions_body(routes, ["I 94", "US 20", "I 80"]))

    with MapboxClient("test-token", transport=httpx.MockTransport(calls.handler)) as client:
        found = find_routes(
            "Chicago, IL",
            "Detroit, MI",
            datetime.now(UTC) + timedelta(hours=1),
            client,
        )

    assert [item.label for item in found.routes] == ["I 94", "US 20", "I 80"]
    assert [item.route_id for item in found.routes] == ["route-1", "route-2", "route-3"]
    assert found.warnings == []
    assert len([url for url in calls.urls if "directions" in url.path]) == 1


def test_unknown_place_and_missing_token_are_clear_errors(monkeypatch):
    calls = MapboxCalls(directions_body([line(42, -88, -83)], ["I 94"]))

    transport = httpx.MockTransport(calls.handler)
    with (
        MapboxClient("test-token", transport=transport) as client,
        pytest.raises(MapboxError, match="Origin could not be found."),
    ):
        find_routes("Nowhere", "Detroit, MI", datetime.now(UTC), client)

    monkeypatch.delenv("MAPBOX_ACCESS_TOKEN", raising=False)
    with pytest.raises(MapboxError, match="The Mapbox access token is not configured."):
        client_from_env()


def test_rejected_token_is_not_repeated_in_the_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "bad test-token"})

    with (
        MapboxClient("test-token", transport=httpx.MockTransport(handler)) as client,
        pytest.raises(MapboxError, match="Mapbox rejected the access token.") as raised,
    ):
        client.geocode("Chicago, IL", role="origin")

    assert "test-token" not in str(raised.value)


def test_a_past_departure_is_sent_one_minute_ahead():
    now = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)

    assert _depart_at_param(now - timedelta(minutes=1), now) == "2026-12-09T15:01:00Z"
    assert _depart_at_param(now + timedelta(hours=3), now) == "2026-12-09T18:00:00Z"


def test_recorded_trips_keep_three_distinct_routes():
    path = Path(__file__).parents[1] / "routing" / "fixtures" / "recorded_trips.json"
    trips = json.loads(path.read_text())

    assert len(trips) == 5
    for trip in trips:
        assert trip["warnings"] == []
        samples = []
        for route in trip["routes"]:
            assert route["distanceMiles"] > 0
            assert route["durationSeconds"] > 0
            assert route["label"]
            samples.append([LonLat(longitude, latitude) for longitude, latitude in route["geometry"]])
        assert len(samples) == 3
        for left, right in combinations(samples, 2):
            assert overlap_fraction(left, right) <= 0.9
            assert overlap_fraction(right, left) <= 0.9


def test_no_route_from_mapbox_does_not_crash_the_caller_with_a_partial_result():
    calls = MapboxCalls({"code": "NoRoute", "routes": [], "message": "No route found"})

    transport = httpx.MockTransport(calls.handler)
    with (
        MapboxClient("test-token", transport=transport) as client,
        pytest.raises(NoRoute, match="No route was found between those places."),
    ):
        find_routes(
            "Chicago, IL",
            "Detroit, MI",
            datetime.now(UTC) + timedelta(hours=1),
            client,
        )
