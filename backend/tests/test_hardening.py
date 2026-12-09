import logging
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone

from routing.analysis import live_services
from routing.management.commands.seed_demo import DEMO_INTERVAL_MILES, DEMO_LOAD_LB
from routing.mapbox import MapboxClient
from routing.throttling import AnalysisRateThrottle
from tests.test_route_analyses import _quiet_services, post_trip, trip
from weather.tomorrow import TomorrowClient, WeatherError


def test_live_services_close_both_clients(monkeypatch):
    closed = []

    class Client:
        def __init__(self, name):
            self.name = name

        def close(self):
            closed.append(self.name)

    monkeypatch.setattr("routing.analysis.client_from_env", lambda: Client("mapbox"))
    monkeypatch.setattr("routing.analysis.tomorrow_from_env", lambda: Client("tomorrow"))
    live_services().close()

    assert closed == ["mapbox", "tomorrow"]


def test_a_weather_client_failure_closes_mapbox(monkeypatch):
    closed = []

    class Client:
        def close(self):
            closed.append("mapbox")

    def missing_key():
        raise WeatherError("The Tomorrow.io API key is not configured.")

    monkeypatch.setattr("routing.analysis.client_from_env", lambda: Client())
    monkeypatch.setattr("routing.analysis.tomorrow_from_env", missing_key)

    with pytest.raises(WeatherError, match="not configured"):
        live_services()

    assert closed == ["mapbox"]


def test_repeated_analyses_are_limited(monkeypatch):
    cache.clear()
    monkeypatch.setattr(AnalysisRateThrottle, "rate", "1/hour", raising=False)
    monkeypatch.setattr("routing.analysis.live_services", _quiet_services)
    first = post_trip(trip())
    second = post_trip(trip())

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.json()["detail"] == "Too many analyses were requested. Try again in 60 minutes."


def test_seed_demo_warms_the_chicago_trip(monkeypatch, capsys):
    seen = {}

    def fake(trip_body, locate=None, forecasts=None):
        seen["trip"] = trip_body
        return {
            "routes": [{}, {}, {}],
            "recommendation": {"recommended_route_id": "route-1", "reason": "I 94 is the only option."},
        }

    monkeypatch.setattr("routing.management.commands.seed_demo.analyze_trip", fake)
    call_command("seed_demo")
    departure = seen["trip"]["departure_at"]

    assert seen["trip"]["origin"] == "Chicago, IL"
    assert seen["trip"]["destination"] == "Detroit, MI"
    assert seen["trip"]["load_weight_lb"] == DEMO_LOAD_LB
    assert seen["trip"]["checkpoint_interval_miles"] == DEMO_INTERVAL_MILES
    assert departure.minute == 0
    assert timezone.now() < departure <= timezone.now() + timedelta(hours=2)
    output = capsys.readouterr().out
    assert "Chicago, IL to Detroit, MI" in output
    assert "I 94 is the only option." in output
    assert "pk." not in output


def test_outbound_logs_omit_api_keys(caplog):
    def mapbox(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-87.6, 41.9]},
                        "properties": {"full_address": "Chicago, IL"},
                    }
                ]
            },
        )

    def tomorrow(request: httpx.Request) -> httpx.Response:
        assert request.url.params["apikey"] == "tomorrow-secret"
        return httpx.Response(401, json={"message": "tomorrow-secret"})

    with caplog.at_level(logging.INFO):
        MapboxClient("pk.secret-token", transport=httpx.MockTransport(mapbox)).geocode(
            "Chicago, IL",
            role="origin",
        )
        with pytest.raises(Exception, match="rejected the API key"):
            TomorrowClient("tomorrow-secret", transport=httpx.MockTransport(tomorrow)).timeline(
                41.9,
                -87.6,
                datetime(2026, 12, 9, 16, tzinfo=UTC),
                datetime(2026, 12, 11, 16, tzinfo=UTC),
            )

    logged = "\n".join(
        record.getMessage()
        for record in caplog.records
        if record.name in {"routing.mapbox", "weather.tomorrow"}
    )
    assert "mapbox geocode status=200" in logged
    assert "tomorrow timeline status=401" in logged
    assert "pk.secret-token" not in logged
    assert "tomorrow-secret" not in logged
    assert "access_token" not in logged
    assert "apikey" not in logged
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
