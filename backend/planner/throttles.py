"""DRF throttle configuration for planner endpoints."""

from rest_framework.throttling import ScopedRateThrottle


class PlanThrottle(ScopedRateThrottle):
    scope = "plan"


class HeatmapThrottle(ScopedRateThrottle):
    scope = "heatmap"


class SuggestThrottle(ScopedRateThrottle):
    scope = "suggest"
