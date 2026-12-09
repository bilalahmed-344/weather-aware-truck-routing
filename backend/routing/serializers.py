from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

CHECKPOINT_INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 100_000
FORECAST_WINDOW = timedelta(hours=48)
DEPARTURE_GRACE = timedelta(minutes=1)
FORECAST_HOUR_COUNT = 49
RISK_LEVELS = ("low", "moderate", "high", "severe", "no-travel")


class AnalysisRequestSerializer(serializers.Serializer):
    origin = serializers.CharField(
        error_messages={
            "blank": "Enter an origin.",
            "required": "Enter an origin.",
        }
    )
    destination = serializers.CharField(
        error_messages={
            "blank": "Enter a destination.",
            "required": "Enter a destination.",
        }
    )
    departure_at = serializers.DateTimeField(
        error_messages={
            "invalid": "Enter a departure date and time.",
            "required": "Enter a departure date and time.",
        }
    )
    load_weight_lb = serializers.FloatField(
        error_messages={
            "invalid": "Enter a load weight in pounds.",
            "required": "Enter a load weight in pounds.",
        }
    )
    checkpoint_interval_miles = serializers.IntegerField(
        error_messages={
            "invalid": "Choose a checkpoint interval of 10, 25, or 50 miles.",
            "required": "Choose a checkpoint interval of 10, 25, or 50 miles.",
        }
    )

    def validate_origin(self, value: str) -> str:
        return value.strip()

    def validate_destination(self, value: str) -> str:
        return value.strip()

    def validate_departure_at(self, value):
        now = timezone.now()
        if value < now - DEPARTURE_GRACE:
            raise serializers.ValidationError("Departure time has already passed.")
        if value > now + FORECAST_WINDOW:
            raise serializers.ValidationError("Departure must be within the next 48 hours.")
        return value

    def validate_load_weight_lb(self, value: float) -> float:
        if value <= 0:
            raise serializers.ValidationError("Load weight must be greater than zero.")
        if value > MAX_LOAD_LB:
            raise serializers.ValidationError("Load weight must be 100,000 lb or less.")
        return value

    def validate_checkpoint_interval_miles(self, value: int) -> int:
        if value not in CHECKPOINT_INTERVALS:
            raise serializers.ValidationError(
                "Choose a checkpoint interval of 10, 25, or 50 miles."
            )
        return value

    def validate(self, attrs):
        origin = attrs["origin"]
        destination = attrs["destination"]
        if origin.casefold() == destination.casefold():
            raise serializers.ValidationError(
                {"destination": "Destination must be different from the origin."}
            )
        return attrs


class LngLatSerializer(serializers.Serializer):
    longitude = serializers.FloatField()
    latitude = serializers.FloatField()


class CheckpointWeatherSerializer(serializers.Serializer):
    wind_mph = serializers.FloatField()
    rain_in_per_hour = serializers.FloatField()
    snow_in_per_hour = serializers.FloatField()
    wind_risk = serializers.ChoiceField(choices=RISK_LEVELS)
    rain_risk = serializers.ChoiceField(choices=RISK_LEVELS)
    snow_risk = serializers.ChoiceField(choices=RISK_LEVELS)
    forecast_at = serializers.DateTimeField()


class CheckpointSerializer(serializers.Serializer):
    id = serializers.CharField()
    distance_along_route_miles = serializers.FloatField()
    longitude = serializers.FloatField()
    latitude = serializers.FloatField()
    eta = serializers.DateTimeField()
    weather = CheckpointWeatherSerializer()
    risk_level = serializers.ChoiceField(choices=RISK_LEVELS)
    forecast_clamped = serializers.BooleanField()


class RouteOptionSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()
    distance_miles = serializers.FloatField()
    duration_seconds = serializers.FloatField()
    geometry = LngLatSerializer(many=True)
    checkpoints = CheckpointSerializer(many=True)
    no_travel_miles = serializers.FloatField()
    severe_miles = serializers.FloatField()
    high_miles = serializers.FloatField()
    average_risk = serializers.FloatField()
    eligible = serializers.BooleanField()


class RecommendationSerializer(serializers.Serializer):
    recommended_route_id = serializers.CharField(allow_blank=True)
    reason = serializers.CharField()


class CorridorSampleSerializer(serializers.Serializer):
    id = serializers.CharField()
    longitude = serializers.FloatField()
    latitude = serializers.FloatField()
    risk_by_hour = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=5),
        min_length=FORECAST_HOUR_COUNT,
        max_length=FORECAST_HOUR_COUNT,
    )


class AnalysisResponseSerializer(serializers.Serializer):
    request = AnalysisRequestSerializer()
    routes = RouteOptionSerializer(many=True)
    recommendation = RecommendationSerializer()
    corridor = CorridorSampleSerializer(many=True)
    corridor_metric = serializers.ChoiceField(choices=["risk"])
    generated_at = serializers.DateTimeField()
