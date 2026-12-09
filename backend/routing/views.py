from rest_framework.response import Response
from rest_framework.views import APIView

from routing.analysis import analyze_trip
from routing.mapbox import MapboxError
from routing.serializers import AnalysisRequestSerializer, AnalysisResponseSerializer
from routing.throttling import AnalysisRateThrottle, ThrottledAnalysis
from weather.tomorrow import WeatherError


class RouteAnalysisView(APIView):
    throttle_classes = (AnalysisRateThrottle,)

    def throttled(self, request, wait):
        raise ThrottledAnalysis(wait)

    def post(self, request):
        incoming = AnalysisRequestSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            payload = analyze_trip(incoming.validated_data)
        except (MapboxError, WeatherError) as error:
            return Response({"detail": str(error)}, status=400)
        body = AnalysisResponseSerializer(payload)
        return Response(body.data)
