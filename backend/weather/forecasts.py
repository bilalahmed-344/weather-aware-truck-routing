from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from django.core.cache import cache

from routing.geo import LonLat, distance_miles
from weather.grid import GridCell, cell_for
from weather.tomorrow import ForecastLimited, HourReading, TomorrowClient, WeatherError

CACHE_TTL_SECONDS = 60 * 60
MAX_NEW_CELLS = 20
FORECAST_HOURS = 48
NEAREST_HOUR_SECONDS = 30 * 60


@dataclass(frozen=True)
class WeatherPoint:
    longitude: float
    latitude: float
    eta: datetime


@dataclass(frozen=True)
class HourlyWeather:
    wind_mph: float
    rain_in_per_hour: float
    snow_in_per_hour: float
    forecast_at: datetime


@dataclass(frozen=True)
class ForecastResult:
    points: list[HourlyWeather]
    warnings: list[str]


class ForecastStore(Protocol):
    def get(self, key: str) -> object | None: ...

    def set(self, key: str, value: object, ttl: int) -> None: ...


class MemoryStore:
    def __init__(self, now):
        self._now = now
        self._items: dict[str, tuple[object, datetime]] = {}

    def get(self, key: str) -> object | None:
        item = self._items.get(key)
        if item is None:
            return None
        value, expires = item
        if self._now() >= expires:
            return None
        return value

    def set(self, key: str, value: object, ttl: int) -> None:
        self._items[key] = (value, self._now() + timedelta(seconds=ttl))


class DjangoStore:
    def get(self, key: str) -> object | None:
        return cache.get(key)

    def set(self, key: str, value: object, ttl: int) -> None:
        cache.set(key, value, ttl)


class TomorrowForecasts:
    def __init__(self, client: TomorrowClient, store: ForecastStore, now=None):
        self._client = client
        self._store = store
        self._now = now or (lambda: datetime.now(UTC))

    def forecasts_for(self, points: list[WeatherPoint]) -> ForecastResult:
        if not points:
            return ForecastResult([], [])

        moments = [_aware(point.eta) for point in points]
        start = _hour(min(moments))
        latest_hour = _hour(max(moments)) + timedelta(hours=1)
        end = max(start + timedelta(hours=FORECAST_HOURS), latest_hour)
        cells = _unique_cells(points)
        available: dict[str, tuple[GridCell, list[HourReading]]] = {}
        missing: list[GridCell] = []
        for cell in cells:
            cached = self._store.get(_cache_key(cell, start))
            if isinstance(cached, list):
                available[cell.cell_id] = (cell, _hours_from_cache(cached))
            elif isinstance(cached, dict) and cached.get("skipped") is True:
                continue
            else:
                missing.append(cell)

        limited = False
        for cell in missing[:MAX_NEW_CELLS]:
            try:
                hours = self._client.timeline(cell.latitude, cell.longitude, start, end)
            except ForecastLimited:
                limited = True
                break
            self._store.set(_cache_key(cell, start), _hours_to_cache(hours), CACHE_TTL_SECONDS)
            available[cell.cell_id] = (cell, hours)

        if not available:
            if limited:
                raise WeatherError("The forecast provider is limiting requests.")
            raise WeatherError("The forecast provider returned an unexpected response.")

        for cell in missing:
            if cell.cell_id not in available:
                self._store.set(_cache_key(cell, start), {"skipped": True}, CACHE_TTL_SECONDS)

        warnings: list[str] = []
        if any(cell_for(point.longitude, point.latitude).cell_id not in available for point in points):
            warnings.append("Some checkpoints use the nearest available forecast cell.")

        forecasts: list[HourlyWeather] = []
        for point in points:
            cell = cell_for(point.longitude, point.latitude)
            series = available.get(cell.cell_id)
            if series is None:
                series = _nearest(cell, available)
            hour = _nearest_hour(series[1], _aware(point.eta))
            if hour is None:
                raise WeatherError("The arrival time is outside the forecast window.")
            forecasts.append(
                HourlyWeather(
                    wind_mph=hour.wind_mph,
                    rain_in_per_hour=hour.rain_in_per_hour,
                    snow_in_per_hour=hour.snow_in_per_hour,
                    forecast_at=hour.time,
                )
            )
        return ForecastResult(forecasts, warnings)


def _unique_cells(points: list[WeatherPoint]) -> list[GridCell]:
    cells = {cell.cell_id: cell for cell in (cell_for(point.longitude, point.latitude) for point in points)}
    return sorted(cells.values(), key=lambda cell: (cell.latitude, cell.longitude))


def _cache_key(cell: GridCell, start: datetime) -> str:
    return f"tomorrow:{cell.cell_id}:{start.strftime('%Y%m%d%H')}"


def _nearest(cell: GridCell, available: dict[str, tuple[GridCell, list[HourReading]]]):
    origin = LonLat(cell.longitude, cell.latitude)
    return min(
        available.values(),
        key=lambda item: distance_miles(origin, LonLat(item[0].longitude, item[0].latitude)),
    )


def _nearest_hour(hours: list[HourReading], eta: datetime) -> HourReading | None:
    best: HourReading | None = None
    best_delta: float | None = None
    for hour in hours:
        delta = abs((hour.time - eta).total_seconds())
        if best is None or best_delta is None or delta < best_delta or (delta == best_delta and hour.time < best.time):
            best = hour
            best_delta = delta
    if best is None or best_delta is None or best_delta > NEAREST_HOUR_SECONDS:
        return None
    return best


def _hours_to_cache(hours: list[HourReading]) -> list[dict]:
    return [
        {
            "time": hour.time.isoformat(),
            "wind": hour.wind_mph,
            "rain": hour.rain_in_per_hour,
            "snow": hour.snow_in_per_hour,
        }
        for hour in hours
    ]


def _hours_from_cache(payload: list) -> list[HourReading]:
    hours: list[HourReading] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        hours.append(
            HourReading(
                time=datetime.fromisoformat(str(item["time"])),
                wind_mph=float(item["wind"]),
                rain_in_per_hour=float(item["rain"]),
                snow_in_per_hour=float(item["snow"]),
            )
        )
    return hours


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _hour(value: datetime) -> datetime:
    return value.replace(minute=0, second=0, microsecond=0)
