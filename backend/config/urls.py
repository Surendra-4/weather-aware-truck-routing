"""URL configuration for the planner API."""

from django.urls import include, path, re_path

from planner.views import not_found

urlpatterns = [
    path("api/", include("planner.urls")),
    re_path(r".*", not_found),
]

handler500 = "planner.views.server_error"
