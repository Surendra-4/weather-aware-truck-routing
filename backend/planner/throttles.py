"""Request limits per endpoint. The rates are in ``REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]``.

Requests are counted per client address. Behind the Vercel rewrite every visitor
can appear as one address, so these act as limits for the whole app rather than
per person.
"""

from rest_framework.throttling import AnonRateThrottle


class PlanThrottle(AnonRateThrottle):
    scope = "plan"


class PrepareThrottle(AnonRateThrottle):
    scope = "prepare"


class HeatmapThrottle(AnonRateThrottle):
    scope = "heatmap"


class SuggestThrottle(AnonRateThrottle):
    scope = "suggest"
