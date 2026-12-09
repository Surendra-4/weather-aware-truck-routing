"""Limits and fixed values shared by the planner.

Risk thresholds live beside the classification code in ``risk.py``. Every other
number that shapes a plan is here, so no module carries its own copy.
"""

# Units
METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237

# The truck. "Load weight" is cargo; TomTom is sent cargo plus the empty truck.
TRUCK_TARE_LB = 35_000
MAX_GROSS_LB = 80_000
MAX_LOAD_LB = 80_000

# Trip input
LABEL_MAX_CHARS = 200
SAME_LOCATION_MI = 1
MAX_DEPART_AHEAD_DAYS = 10
DEPART_PAST_GRACE_MIN = 60

# Routes
MAX_ROUTES = 3
MAX_TRIP_HOURS = 96
ROUTE_MAX_POINTS = 3_000
ROUTE_SIMPLIFY_START_M = 20
# Two routes are the same route if at least 18 of 19 evenly spaced positions
# along them are within a mile of each other.
DUPLICATE_SAMPLES = 19
DUPLICATE_MATCHES = 18
DUPLICATE_WITHIN_MI = 1
# TomTom rejects a departure time that has already passed, so a departure this
# close to now is sent without one.
DEPART_AT_MIN_LEAD_MIN = 5

# Weather sampling. Open-Meteo allows 600 points a minute and 10,000 a day.
# One plan may use this many intervals across all of its routes (at most 363
# checkpoints), and its heatmap at most HEATMAP_MAX_CELLS more points.
ALLOWED_INTERVALS_MI = (10, 25, 50)
MAX_INTERVALS_PER_PLAN = 360
WEATHER_CHUNK = 300
WEATHER_GET_CHUNK = 100
WEATHER_RETRY_AFTER_MAX_WAIT_S = 3
WEATHER_RETRY_AFTER_DEFAULT_S = 60

# Recommendation
AVG_RISK_TIE_TOLERANCE = 0.05

# Heatmap
HEATMAP_HOURS = 48
HEATMAP_MAX_CELLS = 150
HEATMAP_BUFFER_MI = 30
HEATMAP_START_CELL_M = 8_000
HEATMAP_CELL_GROWTH = 1.2
HEATMAP_START_PAST_GRACE_H = 2
HEATMAP_START_AHEAD_DAYS = 11

# Place search
SUGGEST_MIN_CHARS = 3
SUGGEST_MAX_CHARS = 120
SUGGEST_LIMIT = 6
# Places are suggested in these countries only.
SUGGEST_COUNTRIES = ("US", "CA", "MX")

# Cache lifetimes in seconds
WEATHER_CACHE_TTL_S = 1_800
ROUTE_CACHE_TTL_S = 600
SUGGEST_CACHE_TTL_S = 600
# A text finds the same places all day. This is how long the hosting provider's
# cache in front of the server may answer a place search for it, and how long a
# browser may.
SUGGEST_SHARED_TTL_S = 86_400
SUGGEST_BROWSER_TTL_S = 3_600
