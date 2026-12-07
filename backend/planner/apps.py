"""Planner Django application configuration."""

from django.apps import AppConfig


class PlannerConfig(AppConfig):
    """Application configuration for planner endpoints."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "planner"
