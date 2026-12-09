from django.urls import path

from routing.views import RouteAnalysisView

urlpatterns = [
    path("route-analyses/", RouteAnalysisView.as_view(), name="route-analyses"),
]
