from datetime import UTC, datetime, timedelta

from routing.analysis import FORECAST_HOUR_COUNT, analyze_trip
from routing.geo import LonLat
from routing.mapbox import DrivingRoute, Place
from routing.routes import RouteSet
from weather.forecasts import ForecastResult, HourlyWeather

DEPARTURE = datetime(2026, 12, 9, 16, 0, tzinfo=UTC)


class RecordingForecasts:
    def __init__(self):
        self.calls = 0
        self.points = []

    def forecasts_for(self, points):
        self.calls += 1
        self.points = points
        hours = []
        for point in points:
            wind = 48 if point.latitude < 41.5 else 10
            hours.append(HourlyWeather(wind, 0, 0, point.eta))
        return ForecastResult(hours, ["Some checkpoints use the nearest available forecast cell."])


def test_routes_are_ranked_and_the_corridor_uses_the_same_forecast():
    forecasts = RecordingForecasts()
    payload = analyze_trip(_trip(25_000), locate=_locate, forecasts=forecasts)
    routes = {route["id"]: route for route in payload["routes"]}

    assert forecasts.calls == 1
    assert [route["id"] for route in payload["routes"]] == ["route-1", "route-2"]
    assert routes["route-1"]["eligible"] is True
    assert routes["route-1"]["severe_miles"] == 0
    assert routes["route-2"]["severe_miles"] == 30
    assert routes["route-2"]["checkpoints"][0]["weather"]["wind_risk"] == "severe"
    assert payload["recommendation"]["recommended_route_id"] == "route-1"
    assert payload["recommendation"]["reason"] == (
        "Fewest severe miles (0 mi vs 30 mi on US 30). "
        "Some checkpoints use the nearest available forecast cell."
    )
    assert {sample["risk_by_hour"][0] for sample in payload["corridor"] if sample["id"].startswith("route-1")} == {1}
    assert {sample["risk_by_hour"][0] for sample in payload["corridor"] if sample["id"].startswith("route-2")} == {4}
    assert all(len(sample["risk_by_hour"]) == FORECAST_HOUR_COUNT for sample in payload["corridor"])
    assert any(point.eta == DEPARTURE + timedelta(hours=48) for point in forecasts.points)


def test_a_heavy_load_turns_severe_wind_into_no_travel():
    payload = analyze_trip(_trip(45_000), locate=_locate, forecasts=RecordingForecasts())
    south = next(route for route in payload["routes"] if route["id"] == "route-2")

    assert south["eligible"] is False
    assert south["no_travel_miles"] == 30
    assert south["checkpoints"][0]["risk_level"] == "no-travel"
    assert payload["recommendation"]["recommended_route_id"] == "route-1"
    assert payload["recommendation"]["reason"].startswith("Fewest no-travel miles")


def _trip(load):
    return {
        "origin": "Chicago, IL",
        "destination": "Detroit, MI",
        "departure_at": DEPARTURE,
        "load_weight_lb": load,
        "checkpoint_interval_miles": 25,
    }


def _locate(origin, destination, departure):
    return RouteSet(
        origin=Place(origin, -88, 42),
        destination=Place(destination, -85, 42),
        routes=[_route("route-1", "I 94", 42), _route("route-2", "US 30", 41)],
        warnings=[],
    )


def _route(route_id, label, latitude):
    return DrivingRoute(
        route_id=route_id,
        label=label,
        distance_miles=30,
        duration_seconds=3600,
        geometry=tuple(LonLat(-88 + index, latitude) for index in range(4)),
        segment_miles=(10, 10, 10),
        segment_seconds=(1200, 1200, 1200),
    )
