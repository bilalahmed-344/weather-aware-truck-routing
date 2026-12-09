from datetime import timedelta

from django.utils import timezone

from risk_engine.scoring import (
    RouteScore,
    checkpoint_risk,
    rain_risk,
    recommend,
    risk_score,
    round_to,
    segment_miles,
    snow_risk,
    wind_risk_for_load,
)
from routing.checkpoints import build_checkpoints
from routing.geo import sample_points
from routing.mapbox import client_from_env
from routing.routes import find_routes
from weather.forecasts import DjangoStore, TomorrowForecasts, WeatherPoint
from weather.tomorrow import client_from_env as tomorrow_from_env

CORRIDOR_STEP_MILES = 20
GEOMETRY_STEP_MILES = 1
FORECAST_HOURS = 48
FORECAST_HOUR_COUNT = FORECAST_HOURS + 1


class LiveServices:
    """Mapbox and Tomorrow.io clients for one analysis."""

    def __init__(self, mapbox, weather):
        self._mapbox = mapbox
        self._weather = weather
        self.forecasts = TomorrowForecasts(weather, DjangoStore())

    def locate(self, origin: str, destination: str, departure):
        return find_routes(origin, destination, departure, self._mapbox)

    def close(self) -> None:
        self._mapbox.close()
        self._weather.close()

    def __iter__(self):
        yield self.locate
        yield self.forecasts


def live_services() -> LiveServices:
    mapbox = client_from_env()
    try:
        weather = tomorrow_from_env()
    except BaseException:
        mapbox.close()
        raise
    return LiveServices(mapbox, weather)


def analyze_trip(trip: dict, *, locate=None, forecasts=None) -> dict:
    services = None
    if locate is None and forecasts is None:
        services = live_services()
        locate, forecasts = services
    try:
        return _build_analysis(trip, locate, forecasts)
    finally:
        close = getattr(services, "close", None)
        if close:
            close()


def _build_analysis(trip: dict, locate, forecasts) -> dict:
    departure = trip["departure_at"]
    load = trip["load_weight_lb"]
    generated_at = timezone.now()
    route_set = locate(trip["origin"], trip["destination"], departure)

    prepared = []
    weather_points: list[WeatherPoint] = []
    for route in route_set.routes:
        stops = build_checkpoints(route, trip["checkpoint_interval_miles"], departure)
        samples = build_checkpoints(route, CORRIDOR_STEP_MILES, departure)
        prepared.append((route, stops, samples))
        weather_points.extend(WeatherPoint(stop.longitude, stop.latitude, stop.eta) for stop in stops)
        for sample in samples:
            weather_points.extend(
                WeatherPoint(
                    sample.longitude,
                    sample.latitude,
                    departure + timedelta(hours=hour),
                )
                for hour in range(FORECAST_HOUR_COUNT)
            )

    forecast = forecasts.forecasts_for(weather_points)
    if len(forecast.points) != len(weather_points):
        raise RuntimeError("The forecast provider returned an unexpected response.")

    cursor = 0
    built = []
    scores = []
    corridor = []
    horizon = generated_at + timedelta(hours=FORECAST_HOURS)
    for route, stops, samples in prepared:
        stop_count = len(stops)
        stop_weather = forecast.points[cursor : cursor + stop_count]
        cursor += stop_count
        sample_count = len(samples) * FORECAST_HOUR_COUNT
        sample_weather = forecast.points[cursor : cursor + sample_count]
        cursor += sample_count

        checkpoints = []
        for index, (stop, hour) in enumerate(zip(stops, stop_weather, strict=True)):
            checkpoints.append(_checkpoint(route.route_id, index, stop, hour, load, horizon))
        stats = segment_miles(
            [(checkpoint["distance_along_route_miles"], checkpoint["risk_level"]) for checkpoint in checkpoints]
        )
        built.append(_route_payload(route, checkpoints, stats))
        scores.append(
            RouteScore(
                route_id=route.route_id,
                label=route.label,
                duration_seconds=route.duration_seconds,
                no_travel_miles=stats.no_travel_miles,
                severe_miles=stats.severe_miles,
                high_miles=stats.high_miles,
                average_risk=stats.average_risk,
            )
        )
        corridor.extend(_corridor(route.route_id, samples, sample_weather, load))

    ranked, recommendation = recommend(scores)
    order = {route.route_id: index for index, route in enumerate(ranked)}
    built.sort(key=lambda route: order[route["id"]])
    reason = recommendation.reason
    notes = [*route_set.warnings, *forecast.warnings]
    if notes:
        reason = f"{reason} {' '.join(notes)}"

    return {
        "request": {
            "origin": trip["origin"],
            "destination": trip["destination"],
            "departure_at": departure,
            "load_weight_lb": load,
            "checkpoint_interval_miles": trip["checkpoint_interval_miles"],
        },
        "routes": built,
        "recommendation": {
            "recommended_route_id": recommendation.recommended_route_id,
            "reason": reason,
        },
        "corridor": corridor,
        "corridor_metric": "risk",
        "generated_at": generated_at,
    }


def _checkpoint(route_id, index, stop, hour, load, horizon) -> dict:
    wind = wind_risk_for_load(hour.wind_mph, load)
    rain = rain_risk(hour.rain_in_per_hour)
    snow = snow_risk(hour.snow_in_per_hour)
    return {
        "id": f"{route_id}-{index}",
        "distance_along_route_miles": stop.distance_miles,
        "longitude": stop.longitude,
        "latitude": stop.latitude,
        "eta": stop.eta,
        "weather": {
            "wind_mph": hour.wind_mph,
            "rain_in_per_hour": hour.rain_in_per_hour,
            "snow_in_per_hour": hour.snow_in_per_hour,
            "wind_risk": wind,
            "rain_risk": rain,
            "snow_risk": snow,
            "forecast_at": hour.forecast_at,
        },
        "risk_level": checkpoint_risk(hour.wind_mph, hour.rain_in_per_hour, hour.snow_in_per_hour, load),
        "forecast_clamped": stop.eta > horizon,
    }


def _route_payload(route, checkpoints, stats) -> dict:
    geometry = sample_points(route.geometry, GEOMETRY_STEP_MILES)
    return {
        "id": route.route_id,
        "label": route.label,
        "distance_miles": round_to(route.distance_miles, 1),
        "duration_seconds": route.duration_seconds,
        "geometry": [{"longitude": point.longitude, "latitude": point.latitude} for point in geometry],
        "checkpoints": checkpoints,
        "no_travel_miles": stats.no_travel_miles,
        "severe_miles": stats.severe_miles,
        "high_miles": stats.high_miles,
        "average_risk": stats.average_risk,
        "eligible": stats.eligible,
    }


def _corridor(route_id, samples, hours, load) -> list[dict]:
    samples_out = []
    for index, sample in enumerate(samples):
        block = hours[index * FORECAST_HOUR_COUNT : (index + 1) * FORECAST_HOUR_COUNT]
        risk_by_hour = [
            risk_score(
                checkpoint_risk(hour.wind_mph, hour.rain_in_per_hour, hour.snow_in_per_hour, load)
            )
            for hour in block
        ]
        samples_out.append(
            {
                "id": f"{route_id}-corridor-{index}",
                "longitude": sample.longitude,
                "latitude": sample.latitude,
                "risk_by_hour": risk_by_hour,
            }
        )
    return samples_out
