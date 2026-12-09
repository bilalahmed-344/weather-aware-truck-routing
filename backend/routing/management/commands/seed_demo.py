from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from routing.analysis import analyze_trip
from routing.mapbox import MapboxError
from weather.tomorrow import WeatherError

DEMO_ORIGIN = "Chicago, IL"
DEMO_DESTINATION = "Detroit, MI"
DEMO_LOAD_LB = 25_000
DEMO_INTERVAL_MILES = 25


class Command(BaseCommand):
    help = "Warm the forecast cache for the Chicago to Detroit demo trip."

    def handle(self, *args, **options):
        departure = _next_hour()
        trip = {
            "origin": DEMO_ORIGIN,
            "destination": DEMO_DESTINATION,
            "departure_at": departure,
            "load_weight_lb": DEMO_LOAD_LB,
            "checkpoint_interval_miles": DEMO_INTERVAL_MILES,
        }
        try:
            payload = analyze_trip(trip)
        except (MapboxError, WeatherError) as error:
            raise CommandError(str(error)) from error

        reason = payload["recommendation"]["reason"]
        self.stdout.write(
            f"Seeded {DEMO_ORIGIN} to {DEMO_DESTINATION} "
            f"departing {departure.strftime('%Y-%m-%dT%H:%M:%SZ')}."
        )
        self.stdout.write(f"{len(payload['routes'])} routes. {reason}")
        self.stdout.write("Forecast cells stay cached for 60 minutes. Use this departure on the form.")


def _next_hour():
    current = timezone.now()
    return current.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
