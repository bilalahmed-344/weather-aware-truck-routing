import math

from rest_framework.exceptions import Throttled
from rest_framework.throttling import SimpleRateThrottle


class AnalysisRateThrottle(SimpleRateThrottle):
    """Limit how often one client can ask for a new analysis."""

    scope = "route_analysis"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def analysis_limit_message(wait: float | None) -> str:
    minutes = max(1, math.ceil((wait or 60) / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return f"Too many analyses were requested. Try again in {minutes} {unit}."


class ThrottledAnalysis(Throttled):
    def __init__(self, wait=None):
        super().__init__(wait=None, detail=analysis_limit_message(wait))
        self.wait = wait
