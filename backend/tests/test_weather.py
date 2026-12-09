import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from weather.forecasts import (
    CACHE_TTL_SECONDS,
    MAX_NEW_CELLS,
    DjangoStore,
    MemoryStore,
    TomorrowForecasts,
    WeatherPoint,
)
from weather.grid import cell_for
from weather.tomorrow import (
    REQUESTS_PER_SECOND,
    TomorrowClient,
    WeatherError,
    client_from_env,
    parse_timeline,
)

START = datetime(2026, 12, 9, 16, 0, tzinfo=UTC)


class Clock:
    def __init__(self, moment: datetime):
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


class Pace:
    def __init__(self):
        self.time = 0.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.time

    def sleep(self, delay: float) -> None:
        self.slept.append(delay)
        self.time += delay


class ForecastCalls:
    def __init__(self, status: int = 200, limit_after: int | None = None):
        self.urls: list[httpx.URL] = []
        self.status = status
        self.limit_after = limit_after

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(request.url)
        if self.limit_after is not None and len(self.urls) > self.limit_after:
            return httpx.Response(429, json={"message": "slow down test-key"})
        if self.status >= 400:
            return httpx.Response(self.status, json={"message": "bad test-key"})
        latitude = float(request.url.params["location"].split(",")[0])
        return httpx.Response(200, json=_timeline(latitude))


def test_cells_are_half_degree_buckets():
    first = cell_for(-87.6, 41.9)
    nearby = cell_for(-87.9, 41.6)
    east = cell_for(-87.4, 41.9)

    assert first == nearby
    assert first.cell_id != east.cell_id
    assert first.longitude == -87.75
    assert first.latitude == 41.75


def test_rain_and_snow_prefer_their_own_fields_and_ignore_gusts():
    hours = parse_timeline(
        _payload(
            {
                "windSpeed": 10,
                "windGust": 70,
                "rainIntensity": 0.3,
                "snowIntensity": 0.2,
                "precipitationIntensity": 1,
                "precipitationType": 2,
            }
        )
    )

    assert hours[0].wind_mph == 10
    assert hours[0].rain_in_per_hour == 0.3
    assert hours[0].snow_in_per_hour == 0.2


@pytest.mark.parametrize(
    ("kind", "rain", "snow"),
    [(1, 0.4, 0), (3, 0.4, 0), (2, 0, 0.4), (4, 0, 0.4), (0, 0, 0)],
)
def test_precipitation_type_fills_in_when_rain_and_snow_are_absent(kind, rain, snow):
    hours = parse_timeline(
        _payload({"windSpeed": 5, "precipitationIntensity": 0.4, "precipitationType": kind})
    )

    assert hours[0].rain_in_per_hour == rain
    assert hours[0].snow_in_per_hour == snow


def test_requests_stay_within_three_per_second():
    pace = Pace()
    calls = ForecastCalls()
    with TomorrowClient("test-key", httpx.MockTransport(calls.handler), pace.sleep, pace.now) as client:
        for _ in range(REQUESTS_PER_SECOND + 1):
            client.timeline(42, -88, START, START + timedelta(hours=1))

    assert pace.slept == [1]
    assert calls.urls[0].params["units"] == "imperial"
    assert calls.urls[0].params["timesteps"] == "1h"
    assert "windSpeed" in calls.urls[0].params["fields"]
    assert "windGust" not in calls.urls[0].params["fields"]


def test_an_analysis_fetches_at_most_20_cells_and_repeats_from_cache():
    clock = Clock(START)
    calls = ForecastCalls()
    points = _spread_points(25)
    provider = _provider(calls, clock)

    first = provider.forecasts_for(points)
    fetched = len(calls.urls)
    provider.forecasts_for(points)
    clock.moment += timedelta(minutes=30)
    provider.forecasts_for(points)
    during_hour = len(calls.urls)
    clock.moment += timedelta(minutes=31)
    provider.forecasts_for(points)

    assert fetched == MAX_NEW_CELLS
    assert during_hour == MAX_NEW_CELLS
    assert len(calls.urls) == MAX_NEW_CELLS * 2
    assert first.warnings == ["Some checkpoints use the nearest available forecast cell."]
    requested = {float(url.params["location"].split(",")[0]) for url in calls.urls[:MAX_NEW_CELLS]}
    for point, forecast in zip(points, first.points, strict=True):
        center = cell_for(point.longitude, point.latitude).latitude
        if center not in requested:
            assert forecast.wind_mph in requested
            assert forecast.wind_mph != pytest.approx(center)


def test_a_provider_limit_stops_further_calls():
    clock = Clock(START)
    calls = ForecastCalls(limit_after=2)
    provider = _provider(calls, clock)
    result = provider.forecasts_for(_spread_points(6))

    assert len(calls.urls) == 3
    assert len(result.points) == 6
    assert result.warnings == ["Some checkpoints use the nearest available forecast cell."]


def test_a_limit_with_no_cached_cells_is_an_error():
    clock = Clock(START)
    calls = ForecastCalls(limit_after=0)
    provider = _provider(calls, clock)

    with pytest.raises(WeatherError, match="The forecast provider is limiting requests."):
        provider.forecasts_for(_spread_points(2))
    assert len(calls.urls) == 1


def test_the_nearest_forecast_hour_is_used_and_outside_hours_are_refused():
    clock = Clock(START)
    calls = ForecastCalls()
    provider = _provider(calls, clock)
    points = [
        WeatherPoint(-87.6, 41.9, START + timedelta(minutes=20)),
        WeatherPoint(-87.7, 41.8, START + timedelta(minutes=40)),
        WeatherPoint(-87.8, 41.7, START + timedelta(minutes=30)),
    ]

    result = provider.forecasts_for(points)

    assert [item.forecast_at for item in result.points] == [
        START,
        START + timedelta(hours=1),
        START,
    ]
    assert len(calls.urls) == 1

    with pytest.raises(WeatherError, match="The arrival time is outside the forecast window."):
        provider.forecasts_for([WeatherPoint(-87.6, 41.9, START + timedelta(hours=60))])


def test_a_rejected_key_is_not_repeated(monkeypatch):
    calls = ForecastCalls(status=401)
    transport = httpx.MockTransport(calls.handler)
    with (
        TomorrowClient("test-key", transport, lambda delay: None, lambda: 0.0) as client,
        pytest.raises(WeatherError, match="Tomorrow.io rejected the API key.") as raised,
    ):
        client.timeline(42, -88, START, START + timedelta(hours=1))

    assert "test-key" not in str(raised.value)
    monkeypatch.delenv("TOMORROW_API_KEY", raising=False)
    with pytest.raises(WeatherError, match="The Tomorrow.io API key is not configured."):
        client_from_env()


def test_recorded_timeline_has_an_hour_for_each_of_49_hours():
    path = Path(__file__).parents[1] / "weather" / "fixtures" / "timeline.json"
    payload = json.loads(path.read_text())
    hours = parse_timeline(payload)

    assert len(hours) == 49
    assert hours[-1].time - hours[0].time == timedelta(hours=48)
    assert all(hour.wind_mph >= 0 for hour in hours)
    assert all(hour.rain_in_per_hour >= 0 and hour.snow_in_per_hour >= 0 for hour in hours)
    assert "apikey" not in path.read_text().lower()


def test_django_cache_stores_a_cell():
    store = DjangoStore()
    store.set("weather-test-cell", [1], CACHE_TTL_SECONDS)

    assert store.get("weather-test-cell") == [1]


def _provider(calls: ForecastCalls, clock: Clock) -> TomorrowForecasts:
    pace = Pace()
    client = TomorrowClient("test-key", httpx.MockTransport(calls.handler), pace.sleep, pace.now)
    return TomorrowForecasts(client, MemoryStore(clock), clock)


def _spread_points(count: int) -> list[WeatherPoint]:
    return [WeatherPoint(-100, 40 + index * 0.5, START + timedelta(hours=2)) for index in range(count)]


def _timeline(wind: float) -> dict:
    intervals = []
    for hour in range(49):
        stamp = (START + timedelta(hours=hour)).strftime("%Y-%m-%dT%H:%M:%SZ")
        intervals.append(
            {
                "startTime": stamp,
                "values": {"windSpeed": wind, "rainIntensity": 0, "snowIntensity": 0},
            }
        )
    return {"data": {"timelines": [{"timestep": "1h", "intervals": intervals}]}}


def _payload(values: dict) -> dict:
    interval = {"startTime": "2026-12-09T16:00:00Z", "values": values}
    return {"data": {"timelines": [{"timestep": "1h", "intervals": [interval]}]}}
