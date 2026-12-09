import json
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone
from djangorestframework_camel_case.render import CamelCaseJSONRenderer

from routing.geo import LonLat
from routing.mapbox import DrivingRoute, MapboxError, NoRoute, Place
from routing.routes import RouteSet
from routing.serializers import FORECAST_HOUR_COUNT, AnalysisResponseSerializer
from weather.forecasts import ForecastResult, HourlyWeather
from weather.tomorrow import WeatherError

PATH = "/api/route-analyses/"


@pytest.fixture(autouse=True)
def quiet_services(monkeypatch):
    monkeypatch.setattr("routing.analysis.live_services", _quiet_services)


def trip(**overrides):
    departure = timezone.now() + timedelta(hours=1)
    payload = {
        "origin": "Chicago, IL",
        "destination": "Detroit, MI",
        "departureAt": departure.isoformat(),
        "loadWeightLb": 25000,
        "checkpointIntervalMiles": 25,
    }
    payload.update(overrides)
    return payload


def _quiet_services():
    route = DrivingRoute(
        route_id="route-1",
        label="I 94",
        distance_miles=30,
        duration_seconds=3600,
        geometry=(LonLat(-88, 42), LonLat(-87, 42), LonLat(-86, 42), LonLat(-85, 42)),
        segment_miles=(10, 10, 10),
        segment_seconds=(1200, 1200, 1200),
    )

    def locate(origin, destination, departure):
        return RouteSet(
            origin=Place(origin, -87.6, 41.8),
            destination=Place(destination, -83.0, 42.3),
            routes=[route],
            warnings=[],
        )

    class Forecasts:
        def forecasts_for(self, points):
            return ForecastResult(
                [HourlyWeather(12, 0, 0, point.eta) for point in points],
                [],
            )

    return locate, Forecasts()


def post_trip(payload):
    return Client().post(PATH, data=json.dumps(payload), content_type="application/json")


@pytest.mark.django_db
def test_analysis_returns_the_screen_shape(django_assert_num_queries):
    with django_assert_num_queries(0):
        response = post_trip(trip(origin="  Chicago, IL  "))

    body = response.json()
    route = body["routes"][0]

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert set(body) == {
        "request",
        "routes",
        "recommendation",
        "corridor",
        "corridorMetric",
        "generatedAt",
    }
    assert body["request"]["origin"] == "Chicago, IL"
    assert body["request"]["destination"] == "Detroit, MI"
    assert body["request"]["departureAt"].endswith("Z")
    assert body["request"]["loadWeightLb"] == 25000
    assert body["request"]["checkpointIntervalMiles"] == 25
    assert route["id"] == "route-1"
    assert route["label"] == "I 94"
    assert route["eligible"] is True
    assert [stop["distanceAlongRouteMiles"] for stop in route["checkpoints"]] == [0, 25, 30]
    assert route["checkpoints"][0]["riskLevel"] == "low"
    assert route["checkpoints"][0]["weather"]["windMph"] == 12
    assert body["corridorMetric"] == "risk"
    assert all(len(sample["riskByHour"]) == FORECAST_HOUR_COUNT for sample in body["corridor"])
    assert body["recommendation"]["recommendedRouteId"] == "route-1"
    assert body["recommendation"]["reason"] == "I 94 is the only option."
    assert "departure_at" not in body["request"]
    assert "generated_at" not in body


@pytest.mark.parametrize(
    ("message", "error_type"),
    [
        ("No route was found between those places.", NoRoute),
        ("Origin could not be found.", MapboxError),
        ("Destination could not be found.", MapboxError),
        ("The Mapbox access token is not configured.", MapboxError),
        ("Mapbox rejected the access token.", MapboxError),
        ("Mapbox rate limit was reached.", MapboxError),
        ("Mapbox could not be reached.", MapboxError),
        ("The Tomorrow.io API key is not configured.", WeatherError),
        ("Tomorrow.io rejected the API key.", WeatherError),
        ("The forecast provider is limiting requests.", WeatherError),
        ("The forecast provider could not be reached.", WeatherError),
        ("The arrival time is outside the forecast window.", WeatherError),
    ],
)
def test_known_service_errors_use_detail(monkeypatch, message, error_type):
    def fail(origin, destination, departure):
        raise error_type(message)

    monkeypatch.setattr("routing.analysis.live_services", lambda: (fail, None))
    response = post_trip(trip())

    assert response.status_code == 400
    assert response.json() == {"detail": message}


def test_an_unexpected_failure_is_a_generic_500(monkeypatch):
    def explode():
        raise RuntimeError("pk.secret-token")

    monkeypatch.setattr("routing.analysis.live_services", explode)
    response = post_trip(trip())

    assert response.status_code == 500
    assert response.json() == {"detail": "The analysis service failed."}
    assert b"pk." not in response.content
    assert b"Traceback" not in response.content


def test_route_and_corridor_fields_render_in_camel_case():
    moment = timezone.now() + timedelta(hours=1)
    payload = AnalysisResponseSerializer(
        {
            "request": {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure_at": moment,
                "load_weight_lb": 25000,
                "checkpoint_interval_miles": 25,
            },
            "routes": [
                {
                    "id": "i94",
                    "label": "I-94 via Kalamazoo",
                    "distance_miles": 261.6,
                    "duration_seconds": 17136,
                    "geometry": [{"longitude": -87.6298, "latitude": 41.8781}],
                    "checkpoints": [
                        {
                            "id": "i94-0",
                            "distance_along_route_miles": 0,
                            "longitude": -87.6298,
                            "latitude": 41.8781,
                            "eta": moment,
                            "weather": {
                                "wind_mph": 12,
                                "rain_in_per_hour": 0,
                                "snow_in_per_hour": 0,
                                "wind_risk": "low",
                                "rain_risk": "low",
                                "snow_risk": "low",
                                "forecast_at": moment,
                            },
                            "risk_level": "low",
                            "forecast_clamped": False,
                        }
                    ],
                    "no_travel_miles": 0,
                    "severe_miles": 0,
                    "high_miles": 0,
                    "average_risk": 1,
                    "eligible": True,
                }
            ],
            "recommendation": {
                "recommended_route_id": "i94",
                "reason": "Fewest severe miles.",
            },
            "corridor": [
                {
                    "id": "c0",
                    "longitude": -87.6298,
                    "latitude": 41.8781,
                    "risk_by_hour": [1] * FORECAST_HOUR_COUNT,
                }
            ],
            "corridor_metric": "risk",
            "generated_at": moment,
        }
    ).data

    body = json.loads(CamelCaseJSONRenderer().render(payload))
    route = body["routes"][0]
    checkpoint = route["checkpoints"][0]
    sample = body["corridor"][0]

    assert set(route) == {
        "id",
        "label",
        "distanceMiles",
        "durationSeconds",
        "geometry",
        "checkpoints",
        "noTravelMiles",
        "severeMiles",
        "highMiles",
        "averageRisk",
        "eligible",
    }
    assert route["geometry"] == [{"longitude": -87.6298, "latitude": 41.8781}]
    assert checkpoint["distanceAlongRouteMiles"] == 0
    assert checkpoint["riskLevel"] == "low"
    assert checkpoint["forecastClamped"] is False
    assert set(checkpoint["weather"]) == {
        "windMph",
        "rainInPerHour",
        "snowInPerHour",
        "windRisk",
        "rainRisk",
        "snowRisk",
        "forecastAt",
    }
    assert body["recommendation"]["recommendedRouteId"] == "i94"
    assert sample["riskByHour"] == [1] * FORECAST_HOUR_COUNT
    assert "no_travel_miles" not in route
    assert "risk_by_hour" not in sample


def test_same_origin_and_destination_is_rejected():
    response = post_trip(trip(destination="chicago, il"))

    assert response.status_code == 400
    assert response.json()["destination"] == ["Destination must be different from the origin."]


def test_departure_outside_the_forecast_window_is_rejected():
    now = timezone.now()
    too_early = post_trip(trip(departureAt=(now - timedelta(minutes=2)).isoformat()))
    too_late = post_trip(trip(departureAt=(now + timedelta(hours=49)).isoformat()))
    recent = post_trip(trip(departureAt=(now - timedelta(seconds=30)).isoformat()))

    assert too_early.status_code == 400
    assert too_early.json()["departureAt"] == ["Departure time has already passed."]
    assert too_late.status_code == 400
    assert too_late.json()["departureAt"] == ["Departure must be within the next 48 hours."]
    assert recent.status_code == 200


def test_load_and_interval_limits_match_the_form():
    zero = post_trip(trip(loadWeightLb=0))
    heavy = post_trip(trip(loadWeightLb=100_001))
    at_limit = post_trip(trip(loadWeightLb=100_000))
    bad_interval = post_trip(trip(checkpointIntervalMiles=15))

    assert zero.status_code == 400
    assert zero.json()["loadWeightLb"] == ["Load weight must be greater than zero."]
    assert heavy.status_code == 400
    assert heavy.json()["loadWeightLb"] == ["Load weight must be 100,000 lb or less."]
    assert at_limit.status_code == 200
    assert bad_interval.status_code == 400
    assert bad_interval.json()["checkpointIntervalMiles"] == [
        "Choose a checkpoint interval of 10, 25, or 50 miles."
    ]


def test_missing_trip_fields_use_the_form_messages():
    response = post_trip({})

    body = response.json()

    assert response.status_code == 400
    assert body["origin"] == ["Enter an origin."]
    assert body["destination"] == ["Enter a destination."]
    assert body["departureAt"] == ["Enter a departure date and time."]
    assert body["loadWeightLb"] == ["Enter a load weight in pounds."]
    assert body["checkpointIntervalMiles"] == [
        "Choose a checkpoint interval of 10, 25, or 50 miles."
    ]


def test_get_is_not_allowed():
    response = Client().get(PATH)

    assert response.status_code == 405
