"""URL configuration for the planner API."""

from django.urls import include, path, re_path

from planner.views import handle_not_found

urlpatterns = [
    path("api/", include("planner.urls")),
    re_path(r".*", handle_not_found),
]
