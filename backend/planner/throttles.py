"""Request limits per endpoint. The rates are in ``REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]``.

Behind the Vercel rewrite every visitor can appear as one address, so these act
as limits for the whole app rather than per person.
"""

from rest_framework.throttling import SimpleRateThrottle


class _ByAddress(SimpleRateThrottle):
    """Count requests per client address under the subclass's ``scope``."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class PlanThrottle(_ByAddress):
    scope = "plan"


class HeatmapThrottle(_ByAddress):
    scope = "heatmap"


class SuggestThrottle(_ByAddress):
    scope = "suggest"
