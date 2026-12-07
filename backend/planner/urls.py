"""Planner API URL routes."""

from django.urls import path

from .views import HeatmapView, PlanView, SuggestView, health

urlpatterns = [
    path("health", health, name="health"),
    path("plan", PlanView.as_view(), name="plan"),
    path("heatmap", HeatmapView.as_view(), name="heatmap"),
    path("geocode/suggest", SuggestView.as_view(), name="suggest"),
]
