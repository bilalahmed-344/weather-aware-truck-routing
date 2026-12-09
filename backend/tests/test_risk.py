import pytest

from risk_engine.scoring import (
    RISK_SCORE,
    RouteScore,
    checkpoint_risk,
    combined_risk,
    rain_risk,
    recommend,
    segment_miles,
    snow_risk,
    wind_risk_for_load,
)


def test_scores_use_the_one_to_five_scale():
    assert RISK_SCORE == {
        "low": 1,
        "moderate": 2,
        "high": 3,
        "severe": 4,
        "no-travel": 5,
    }


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "level"),
    [
        (24.9, 80_000, "low"),
        (25, 10_000, "moderate"),
        (34.9, 80_000, "moderate"),
        (35, 40_000, "high"),
        (44, 40_000, "high"),
        (35, 40_001, "severe"),
        (44.9, 40_001, "severe"),
        (45, 30_000, "severe"),
        (54, 30_000, "severe"),
        (45, 30_001, "no-travel"),
        (48, 25_000, "severe"),
        (48, 45_000, "no-travel"),
        (54.9, 45_000, "no-travel"),
        (55, 0, "no-travel"),
        (70, 25_000, "no-travel"),
    ],
)
def test_wind_bands_and_load_rules(wind_mph, load_lb, level):
    assert wind_risk_for_load(wind_mph, load_lb) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0.09, "low"),
        (0.1, "moderate"),
        (0.24, "moderate"),
        (0.25, "high"),
        (0.49, "high"),
        (0.5, "severe"),
        (1, "severe"),
        (1.01, "no-travel"),
    ],
)
def test_rain_bands(inches, level):
    assert rain_risk(inches) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0.49, "low"),
        (0.5, "moderate"),
        (0.99, "moderate"),
        (1, "high"),
        (1.99, "high"),
        (2, "severe"),
        (3, "severe"),
        (3.01, "no-travel"),
    ],
)
def test_snow_bands(inches, level):
    assert snow_risk(inches) == level


def test_checkpoint_risk_is_the_worst_condition():
    assert checkpoint_risk(10, 0.3, 0.2, 25_000) == "high"
    assert checkpoint_risk(48, 0, 0, 45_000) == "no-travel"
    assert combined_risk([]) == "low"


def test_segment_uses_the_worse_endpoint():
    stats = segment_miles(
        [
            (0, "low"),
            (25, "severe"),
        ]
    )
    split = segment_miles(
        [
            (0, "severe"),
            (40, "high"),
            (100, "low"),
        ]
    )

    assert stats.severe_miles == 25
    assert stats.high_miles == 0
    assert stats.eligible is True
    assert split.severe_miles == 40
    assert split.high_miles == 60
    assert split.average_risk == 3.4


def test_a_severe_start_still_marks_the_following_miles():
    stats = segment_miles([(0, "severe"), (10, "low")])

    assert stats.severe_miles == 10
    assert stats.high_miles == 0
    assert stats.average_risk == 4


def test_no_travel_miles_make_the_route_ineligible():
    stats = segment_miles([(0, "low"), (100, "no-travel")])

    assert stats.no_travel_miles == 100
    assert stats.eligible is False
    assert stats.average_risk == 5


def test_one_checkpoint_has_no_segment_miles():
    stats = segment_miles([(0, "severe")])

    assert stats.no_travel_miles == 0
    assert stats.severe_miles == 0
    assert stats.average_risk == 1
    assert stats.eligible is True


def route(route_id, label, **stats):
    values = {
        "duration_seconds": 10_000,
        "no_travel_miles": 0,
        "severe_miles": 0,
        "high_miles": 0,
        "average_risk": 1,
    }
    values.update(stats)
    return RouteScore(route_id=route_id, label=label, **values)


def test_ranking_prefers_fewer_severe_miles_over_a_shorter_trip():
    ranked, recommendation = recommend(
        [
            route("toledo", "I-80 via Toledo", no_travel_miles=100, duration_seconds=17_400),
            route("i94", "I-94 via Kalamazoo", severe_miles=150, duration_seconds=17_100),
            route("fort-wayne", "I-69 via Fort Wayne", high_miles=125, average_risk=1.77, duration_seconds=21_300),
        ]
    )

    assert [item.route_id for item in ranked] == ["fort-wayne", "i94", "toledo"]
    assert [item.eligible for item in ranked] == [True, True, False]
    assert recommendation.recommended_route_id == "fort-wayne"
    assert recommendation.reason == (
        "Fewest severe miles (0 mi vs 150 mi on I-94 via Kalamazoo)."
    )


def test_unsafe_routes_stay_in_the_list_and_still_produce_a_recommendation():
    ranked, recommendation = recommend(
        [
            route("north", "Northern", no_travel_miles=80, duration_seconds=10_000),
            route("south", "Southern", no_travel_miles=20, severe_miles=40, duration_seconds=20_000),
        ]
    )

    assert [item.route_id for item in ranked] == ["south", "north"]
    assert recommendation.recommended_route_id == "south"
    assert recommendation.reason == "Fewest no-travel miles (20 mi vs 80 mi on Northern)."


def test_remaining_tie_breaks_match_the_screen():
    high, high_recommendation = recommend(
        [
            route("longer", "Longer", high_miles=40, duration_seconds=9_000),
            route("shorter", "Shorter", high_miles=10, duration_seconds=12_000),
        ]
    )
    average, average_recommendation = recommend(
        [
            route("rougher", "Rougher", average_risk=2.4),
            route("calmer", "Calmer", average_risk=1.77),
        ]
    )
    fastest, fastest_recommendation = recommend(
        [
            route("slow", "Slow", duration_seconds=21_300),
            route("fast", "Fast", duration_seconds=17_100),
        ]
    )

    assert [item.route_id for item in high] == ["shorter", "longer"]
    assert high_recommendation.reason == "Fewest high-risk miles (10 mi vs 40 mi on Longer)."
    assert [item.route_id for item in average] == ["calmer", "rougher"]
    assert average_recommendation.reason == "Lowest average risk (1.8 vs 2.4 on Rougher)."
    assert [item.route_id for item in fastest] == ["fast", "slow"]
    assert fastest_recommendation.reason == (
        "Shortest travel time among routes with the same risk (4 h 45 min vs 5 h 55 min on Slow)."
    )


def test_a_single_route_and_an_empty_list_have_reasons():
    ranked, recommendation = recommend([route("only", "Only route")])
    empty_ranked, empty = recommend([])

    assert [item.route_id for item in ranked] == ["only"]
    assert recommendation.reason == "Only route is the only option."
    assert empty_ranked == []
    assert empty.recommended_route_id == ""
    assert empty.reason == "No routes were returned."
