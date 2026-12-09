import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

RISK_LEVELS = ("low", "moderate", "high", "severe", "no-travel")
RISK_SCORE = {
    "low": 1,
    "moderate": 2,
    "high": 3,
    "severe": 4,
    "no-travel": 5,
}


def risk_score(level: str) -> int:
    try:
        return RISK_SCORE[level]
    except KeyError as error:
        raise ValueError(f"Unknown risk level: {level}") from error


def worse_risk(left: str, right: str) -> str:
    return left if risk_score(left) >= risk_score(right) else right


def wind_risk_for_load(wind_mph: float, load_weight_lb: float) -> str:
    if wind_mph >= 55:
        return "no-travel"
    if wind_mph >= 45 and load_weight_lb > 30_000:
        return "no-travel"
    if wind_mph >= 45:
        return "severe"
    if wind_mph >= 35 and load_weight_lb > 40_000:
        return "severe"
    if wind_mph >= 35:
        return "high"
    if wind_mph >= 25:
        return "moderate"
    return "low"


def rain_risk(inches_per_hour: float) -> str:
    if inches_per_hour > 1:
        return "no-travel"
    if inches_per_hour >= 0.5:
        return "severe"
    if inches_per_hour >= 0.25:
        return "high"
    if inches_per_hour >= 0.1:
        return "moderate"
    return "low"


def snow_risk(inches_per_hour: float) -> str:
    if inches_per_hour > 3:
        return "no-travel"
    if inches_per_hour >= 2:
        return "severe"
    if inches_per_hour >= 1:
        return "high"
    if inches_per_hour >= 0.5:
        return "moderate"
    return "low"


def combined_risk(levels: list[str]) -> str:
    worst = "low"
    for level in levels:
        worst = worse_risk(worst, level)
    return worst


def checkpoint_risk(
    wind_mph: float,
    rain_in_per_hour: float,
    snow_in_per_hour: float,
    load_weight_lb: float,
) -> str:
    return combined_risk(
        [
            wind_risk_for_load(wind_mph, load_weight_lb),
            rain_risk(rain_in_per_hour),
            snow_risk(snow_in_per_hour),
        ]
    )


def round_to(value: float, places: int) -> float:
    quant = Decimal(1).scaleb(-places)
    rounded = Decimal(str(value)).quantize(quant, rounding=ROUND_HALF_UP)
    return float(rounded)


@dataclass(frozen=True)
class SegmentMiles:
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    average_risk: float

    @property
    def eligible(self) -> bool:
        return self.no_travel_miles == 0


def segment_miles(checkpoints: list[tuple[float, str]]) -> SegmentMiles:
    """Miles belong to the segment, scored by the worse of its two endpoints."""
    buckets = {level: 0.0 for level in RISK_LEVELS}
    covered = 0.0

    for index in range(1, len(checkpoints)):
        start_miles, start_level = checkpoints[index - 1]
        end_miles, end_level = checkpoints[index]
        length = end_miles - start_miles
        if length <= 0:
            continue
        buckets[worse_risk(start_level, end_level)] += length
        covered += length

    if covered == 0:
        average = 1.0
    else:
        weighted = sum(buckets[level] * RISK_SCORE[level] for level in RISK_LEVELS)
        average = weighted / covered

    return SegmentMiles(
        no_travel_miles=round_to(buckets["no-travel"], 1),
        severe_miles=round_to(buckets["severe"], 1),
        high_miles=round_to(buckets["high"], 1),
        average_risk=round_to(average, 2),
    )


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    label: str
    duration_seconds: float
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    average_risk: float

    @property
    def eligible(self) -> bool:
        return self.no_travel_miles == 0


@dataclass(frozen=True)
class Recommendation:
    recommended_route_id: str
    reason: str


def rank_routes(routes: list[RouteScore]) -> list[RouteScore]:
    return sorted(
        routes,
        key=lambda route: (
            route.no_travel_miles,
            route.severe_miles,
            route.high_miles,
            route.average_risk,
            route.duration_seconds,
        ),
    )


def recommend(routes: list[RouteScore]) -> tuple[list[RouteScore], Recommendation]:
    ranked = rank_routes(routes)
    return ranked, _recommendation_for(ranked)


def _recommendation_for(routes: list[RouteScore]) -> Recommendation:
    if not routes:
        return Recommendation("", "No routes were returned.")

    best = routes[0]
    if len(routes) == 1:
        return Recommendation(best.route_id, f"{best.label} is the only option.")

    runner_up = routes[1]
    if best.no_travel_miles != runner_up.no_travel_miles:
        reason = (
            "Fewest no-travel miles "
            f"({_format_miles(best.no_travel_miles)} vs "
            f"{_format_miles(runner_up.no_travel_miles)} on {runner_up.label})."
        )
    elif best.severe_miles != runner_up.severe_miles:
        reason = (
            "Fewest severe miles "
            f"({_format_miles(best.severe_miles)} vs "
            f"{_format_miles(runner_up.severe_miles)} on {runner_up.label})."
        )
    elif best.high_miles != runner_up.high_miles:
        reason = (
            "Fewest high-risk miles "
            f"({_format_miles(best.high_miles)} vs "
            f"{_format_miles(runner_up.high_miles)} on {runner_up.label})."
        )
    elif best.average_risk != runner_up.average_risk:
        reason = (
            "Lowest average risk "
            f"({_format_one_decimal(best.average_risk)} vs "
            f"{_format_one_decimal(runner_up.average_risk)} on {runner_up.label})."
        )
    else:
        reason = (
            "Shortest travel time among routes with the same risk "
            f"({_format_duration(best.duration_seconds)} vs "
            f"{_format_duration(runner_up.duration_seconds)} on {runner_up.label})."
        )
    return Recommendation(best.route_id, reason)


def _format_miles(miles: float) -> str:
    rounded = math.floor(miles + 0.5)
    return f"{int(rounded):,} mi"


def _format_one_decimal(value: float) -> str:
    rounded = Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{rounded:.1f}"


def _format_duration(seconds: float) -> str:
    minutes = max(0, math.floor(seconds / 60 + 0.5))
    hours = minutes // 60
    remainder = minutes % 60
    if hours == 0:
        return f"{remainder} min"
    if remainder == 0:
        return f"{hours} h"
    return f"{hours} h {remainder} min"
