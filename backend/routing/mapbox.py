import logging
import os
import time
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Self
from urllib.parse import quote

import httpx

from routing.geo import LonLat

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
TRUCK_HEIGHT_M = 4.11
TRUCK_WIDTH_M = 2.59
DIRECTIONS_TIMEOUT = 8.0


class MapboxError(Exception):
    """A Mapbox call failed in a way the screen can show."""


class NoRoute(MapboxError):
    pass


@dataclass(frozen=True)
class Place:
    name: str
    longitude: float
    latitude: float

    @property
    def point(self) -> LonLat:
        return LonLat(self.longitude, self.latitude)


@dataclass(frozen=True)
class DrivingRoute:
    route_id: str
    label: str
    distance_miles: float
    duration_seconds: float
    geometry: tuple[LonLat, ...]
    segment_miles: tuple[float, ...] = ()
    segment_seconds: tuple[float, ...] = ()


class MapboxClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        if not token.strip():
            raise MapboxError("The Mapbox access token is not configured.")
        self._token = token
        self._http = httpx.Client(transport=transport, timeout=DIRECTIONS_TIMEOUT)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def geocode(self, query: str, *, role: str) -> Place:
        text = query.strip()
        if not text or ";" in text:
            raise MapboxError(_missing_place(role))

        payload = self._get(
            "https://api.mapbox.com/search/geocode/v6/forward",
            params={"q": text, "limit": 1, "autocomplete": "false"},
        )
        features = payload.get("features") if isinstance(payload, dict) else None
        if not features:
            raise MapboxError(_missing_place(role))

        feature = features[0]
        coordinates = feature.get("geometry", {}).get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) < 2:
            raise MapboxError(_missing_place(role))
        properties = feature.get("properties") or {}
        name = properties.get("full_address") or properties.get("name") or text
        return Place(name=str(name), longitude=float(coordinates[0]), latitude=float(coordinates[1]))

    def directions(
        self,
        points: list[LonLat],
        depart_at: datetime,
        *,
        alternatives: bool = True,
    ) -> list[DrivingRoute]:
        if len(points) < 2:
            raise NoRoute("No route was found between those places.")

        coordinate_path = ";".join(f"{point.longitude:.6f},{point.latitude:.6f}" for point in points)
        encoded = quote(coordinate_path, safe=",;")
        payload = self._get(
            f"https://api.mapbox.com/directions/v5/mapbox/driving-traffic/{encoded}",
            params={
                "alternatives": "true" if alternatives else "false",
                "geometries": "geojson",
                "overview": "full",
                "annotations": "distance,duration",
                "depart_at": _depart_at_param(depart_at),
                "max_height": TRUCK_HEIGHT_M,
                "max_width": TRUCK_WIDTH_M,
            },
        )
        return _parse_routes(payload)

    def _get(self, url: str, params: dict) -> dict:
        request_params = {**params, "access_token": self._token}
        operation = "directions" if "/directions/" in url else "geocode"
        started = time.perf_counter()
        try:
            response = self._http.get(url, params=request_params)
        except httpx.HTTPError as error:
            logger.info("mapbox %s unreachable", operation)
            raise MapboxError("Mapbox could not be reached.") from error
        logger.info(
            "mapbox %s status=%s duration_ms=%s",
            operation,
            response.status_code,
            int((time.perf_counter() - started) * 1000),
        )

        if response.status_code == 401:
            raise MapboxError("Mapbox rejected the access token.")
        if response.status_code == 429:
            raise MapboxError("Mapbox rate limit was reached.")
        try:
            payload = response.json()
        except ValueError as error:
            raise MapboxError("Mapbox returned an unexpected response.") from error
        if response.status_code >= 400:
            raise MapboxError(_safe_message(payload, "Mapbox could not return a route."))
        if not isinstance(payload, dict):
            raise MapboxError("Mapbox returned an unexpected response.")
        return payload


def client_from_env(transport: httpx.BaseTransport | None = None) -> MapboxClient:
    return MapboxClient(os.environ.get("MAPBOX_ACCESS_TOKEN", ""), transport=transport)


def _missing_place(role: str) -> str:
    if role == "origin":
        return "Origin could not be found."
    return "Destination could not be found."


def _depart_at_param(value: datetime, now: datetime | None = None) -> str:
    current = now or datetime.now(UTC)
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    else:
        value = value.astimezone(UTC)
    current = current.astimezone(UTC)
    if value <= current:
        value = current + timedelta(minutes=1)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_routes(payload: dict) -> list[DrivingRoute]:
    code = payload.get("code")
    routes = payload.get("routes")
    if code not in (None, "Ok") or not isinstance(routes, list) or not routes:
        raise NoRoute("No route was found between those places.")

    parsed: list[DrivingRoute] = []
    for route in routes:
        geometry = _geometry(route)
        if len(geometry) < 2:
            continue
        parsed.append(
            DrivingRoute(
                route_id="",
                label=_label(route),
                distance_miles=float(route.get("distance", 0)) / METERS_PER_MILE,
                duration_seconds=float(route.get("duration", 0)),
                geometry=tuple(geometry),
                segment_miles=_segments(route, "distance", METERS_PER_MILE),
                segment_seconds=_segments(route, "duration", 1),
            )
        )
    if not parsed:
        raise NoRoute("No route was found between those places.")
    return parsed


def _geometry(route: dict) -> list[LonLat]:
    coordinates = route.get("geometry", {}).get("coordinates")
    if not isinstance(coordinates, list):
        return []
    points: list[LonLat] = []
    for pair in coordinates:
        if isinstance(pair, list) and len(pair) >= 2:
            points.append(LonLat(longitude=float(pair[0]), latitude=float(pair[1])))
    return points


def _label(route: dict) -> str:
    legs = route.get("legs")
    if not isinstance(legs, list):
        return "Route"
    names: list[str] = []
    for leg in legs:
        summary = str(leg.get("summary") or "").strip()
        if summary and summary not in names:
            names.append(summary)
    return ", ".join(names) if names else "Route"


def _segments(route: dict, key: str, divisor: float) -> tuple[float, ...]:
    legs = route.get("legs")
    if not isinstance(legs, list):
        return ()
    values: list[float] = []
    for leg in legs:
        annotation = leg.get("annotation") or {}
        raw = annotation.get(key)
        if not isinstance(raw, list):
            return ()
        values.extend(float(item) / divisor for item in raw)
    return tuple(values)


def _safe_message(payload: object, fallback: str) -> str:
    if not isinstance(payload, dict):
        return fallback
    message = payload.get("message")
    if not isinstance(message, str):
        return fallback
    text = message.strip()
    if not text or len(text) > 180 or "<" in text or "access_token" in text or "pk." in text:
        return fallback
    return text


def renumber(routes: list[DrivingRoute]) -> list[DrivingRoute]:
    counts: dict[str, int] = {}
    numbered: list[DrivingRoute] = []
    for index, route in enumerate(routes, start=1):
        base = route.label or "Route"
        counts[base] = counts.get(base, 0) + 1
        label = base if counts[base] == 1 else f"{base} ({counts[base]})"
        numbered.append(replace(route, route_id=f"route-{index}", label=label))
    return numbered
