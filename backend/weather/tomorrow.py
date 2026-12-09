import logging
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Self

import httpx

logger = logging.getLogger(__name__)

REQUESTS_PER_SECOND = 3
FIELDS = (
    "windSpeed",
    "precipitationIntensity",
    "precipitationType",
    "rainIntensity",
    "snowIntensity",
)


class WeatherError(Exception):
    """A forecast call failed in a way the screen can show."""


class ForecastLimited(WeatherError):
    pass


@dataclass(frozen=True)
class HourReading:
    time: datetime
    wind_mph: float
    rain_in_per_hour: float
    snow_in_per_hour: float


class TomorrowClient:
    def __init__(
        self,
        api_key: str,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
        now=time.monotonic,
    ):
        if not api_key.strip():
            raise WeatherError("The Tomorrow.io API key is not configured.")
        self._api_key = api_key
        self._http = httpx.Client(transport=transport, timeout=8.0)
        self._sleep = sleep
        self._now = now
        self._sent: list[float] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def timeline(self, latitude: float, longitude: float, start: datetime, end: datetime) -> list[HourReading]:
        self._acquire()
        started = time.perf_counter()
        try:
            response = self._http.get(
                "https://api.tomorrow.io/v4/timelines",
                params={
                    "location": f"{latitude:.4f},{longitude:.4f}",
                    "fields": ",".join(FIELDS),
                    "timesteps": "1h",
                    "units": "imperial",
                    "timezone": "UTC",
                    "startTime": _stamp(start),
                    "endTime": _stamp(end),
                    "apikey": self._api_key,
                },
            )
        except httpx.HTTPError as error:
            logger.info("tomorrow timeline unreachable")
            raise WeatherError("The forecast provider could not be reached.") from error
        logger.info(
            "tomorrow timeline status=%s duration_ms=%s",
            response.status_code,
            int((time.perf_counter() - started) * 1000),
        )

        if response.status_code == 429:
            raise ForecastLimited("The forecast provider is limiting requests.")
        if response.status_code == 401:
            raise WeatherError("Tomorrow.io rejected the API key.")
        try:
            payload = response.json()
        except ValueError as error:
            raise WeatherError("The forecast provider returned an unexpected response.") from error
        if response.status_code >= 400:
            raise WeatherError(_safe_message(payload, self._api_key))
        if not isinstance(payload, dict):
            raise WeatherError("The forecast provider returned an unexpected response.")
        return parse_timeline(payload)

    def _acquire(self) -> None:
        current = self._now()
        if len(self._sent) >= REQUESTS_PER_SECOND:
            delay = self._sent[-REQUESTS_PER_SECOND] + 1 - current
            if delay > 0:
                self._sleep(delay)
                current = self._now()
        self._sent.append(current)


def client_from_env(transport: httpx.BaseTransport | None = None) -> TomorrowClient:
    return TomorrowClient(os.environ.get("TOMORROW_API_KEY", ""), transport=transport)


def parse_timeline(payload: dict) -> list[HourReading]:
    timelines = payload.get("data", {}).get("timelines") if isinstance(payload.get("data"), dict) else None
    if not isinstance(timelines, list):
        raise WeatherError("The forecast provider returned an unexpected response.")

    intervals: list = []
    for timeline in timelines:
        if not isinstance(timeline, dict):
            continue
        if timeline.get("timestep") in (None, "1h"):
            raw = timeline.get("intervals")
            if isinstance(raw, list):
                intervals = raw
                break
    hours: list[HourReading] = []
    for interval in intervals:
        if not isinstance(interval, dict):
            continue
        stamp = interval.get("startTime")
        values = interval.get("values")
        if not isinstance(stamp, str) or not isinstance(values, dict):
            continue
        rain, snow = _rain_and_snow(values)
        hours.append(
            HourReading(
                time=_parse_stamp(stamp),
                wind_mph=_nonnegative(values.get("windSpeed")),
                rain_in_per_hour=rain,
                snow_in_per_hour=snow,
            )
        )
    return hours


def _rain_and_snow(values: dict) -> tuple[float, float]:
    rain = _optional_number(values.get("rainIntensity"))
    snow = _optional_number(values.get("snowIntensity"))
    if rain is not None or snow is not None:
        return _nonnegative(rain), _nonnegative(snow)

    intensity = _nonnegative(values.get("precipitationIntensity"))
    kind = values.get("precipitationType")
    if kind in (2, 4):
        return 0.0, intensity
    if kind == 0:
        return 0.0, 0.0
    return intensity, 0.0


def _optional_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _nonnegative(value: object) -> float:
    number = _optional_number(value)
    if number is None:
        return 0.0
    return max(number, 0.0)


def _parse_stamp(value: str) -> datetime:
    text = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def _stamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    else:
        value = value.astimezone(UTC)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_message(payload: object, api_key: str) -> str:
    fallback = "The forecast provider could not return a forecast."
    if not isinstance(payload, dict):
        return fallback
    message = payload.get("message")
    if not isinstance(message, str):
        return fallback
    text = message.replace(api_key, "").strip()
    if not text or len(text) > 180 or "<" in text or "apikey" in text.lower():
        return fallback
    return text
