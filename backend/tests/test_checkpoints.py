from datetime import UTC, datetime, timedelta

import pytest

from routing.checkpoints import build_checkpoints, checkpoint_distances
from routing.geo import LonLat
from routing.mapbox import DrivingRoute

DEPARTURE = datetime(2026, 12, 9, 16, 0, tzinfo=UTC)


def route_with_traffic() -> DrivingRoute:
    return DrivingRoute(
        route_id="route-1",
        label="I 94",
        distance_miles=30,
        duration_seconds=1200,
        geometry=(
            LonLat(0, 0),
            LonLat(1, 0),
            LonLat(2, 0),
            LonLat(3, 0),
        ),
        segment_miles=(10, 10, 10),
        segment_seconds=(100, 1000, 100),
    )


def test_checkpoint_miles_include_the_start_and_the_destination():
    assert checkpoint_distances(25, 10) == [0, 10, 20, 25]
    assert checkpoint_distances(25, 25) == [0, 25]
    assert checkpoint_distances(25, 50) == [0, 25]
    assert checkpoint_distances(30.4, 10) == [0, 10, 20, 30.4]
    assert checkpoint_distances(0, 10) == [0]


def test_etas_follow_segment_duration_instead_of_average_speed():
    stops = build_checkpoints(route_with_traffic(), 10, DEPARTURE)
    elapsed = [(stop.eta - DEPARTURE).total_seconds() for stop in stops]

    assert [stop.distance_miles for stop in stops] == [0, 10, 20, 30]
    assert [stop.checkpoint_id for stop in stops] == ["route-1-0", "route-1-1", "route-1-2", "route-1-3"]
    assert elapsed == [0, 100, 1100, 1200]
    assert (stops[0].longitude, stops[0].latitude) == (0, 0)
    assert (stops[-1].longitude, stops[-1].latitude) == (3, 0)
    assert stops[1].eta == DEPARTURE + timedelta(seconds=100)


def test_a_checkpoint_inside_a_slow_segment_uses_that_segment_time():
    stops = build_checkpoints(route_with_traffic(), 15, DEPARTURE)
    middle = stops[1]

    assert middle.distance_miles == 15
    assert middle.longitude == 1.5
    assert middle.latitude == 0
    assert (middle.eta - DEPARTURE).total_seconds() == 600


def test_the_last_eta_matches_the_route_duration():
    driving = route_with_traffic()
    stops = build_checkpoints(driving, 50, DEPARTURE)
    arrival = stops[-1].eta - DEPARTURE

    assert len(stops) == 2
    assert abs(arrival.total_seconds() - driving.duration_seconds) < 60


def test_segment_times_are_scaled_to_the_route_duration():
    driving = DrivingRoute(
        route_id="route-2",
        label="I 80",
        distance_miles=20,
        duration_seconds=2400,
        geometry=(LonLat(0, 0), LonLat(1, 0), LonLat(2, 0)),
        segment_miles=(10, 10),
        segment_seconds=(100, 1000),
    )
    stops = build_checkpoints(driving, 10, DEPARTURE)
    elapsed = [(stop.eta - DEPARTURE).total_seconds() for stop in stops]

    assert elapsed[0] == 0
    assert elapsed[1] == pytest.approx(100 * (2400 / 1100))
    assert abs(elapsed[-1] - 2400) < 1


def test_missing_annotations_still_arrive_on_time():
    driving = DrivingRoute(
        route_id="route-3",
        label="US 30",
        distance_miles=20,
        duration_seconds=3600,
        geometry=(LonLat(-88, 42), LonLat(-87, 42), LonLat(-86, 42)),
    )
    stops = build_checkpoints(driving, 50, DEPARTURE)

    assert stops[0].eta == DEPARTURE
    assert abs((stops[-1].eta - DEPARTURE).total_seconds() - 3600) < 1
    assert (stops[0].longitude, stops[0].latitude) == (-88, 42)
    assert (stops[-1].longitude, stops[-1].latitude) == (-86, 42)
