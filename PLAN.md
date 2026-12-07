# PLAN.md — Weather-Aware Truck Routing

Written 2026-12-07, revised the same day after a builder's-eye review. Third-party limits and version numbers were read from official pages on that date.

## 0. How to use this plan

- Read `ASSIGNMENT.md` and `AGENTS.md` first. This plan is complete on its own; you have no access to the conversation that produced it.
- Do the steps in §12 in order. Each step lists **Files**, **Do** and **Verify**. A step is done only when its Verify passes.
- **Order of work for each step:** run the Verify; commit the code as `M2.3: <what you did>`; then add a line to "Done" in `PROGRESS.md` with that commit's hash. The `PROGRESS.md` edit goes into the next step's commit. At the end of each milestone, write the milestone self-check, commit `PROGRESS.md` on its own (`M2: progress`), and push (once the repository exists, from M1.2).
- **Pre-approved fallbacks** are in §9.6. Using one is following the plan. Note it in the step's `PROGRESS.md` line and continue.
- **Targets.** A Verify line marked "target" depends on a third party's speed. If it is missed, record the measured number in `PROGRESS.md` and continue. Every other Verify line is pass or fail.
- Anything else that is wrong or impossible: stop and write it under "Blocked" in `PROGRESS.md`, as `AGENTS.md` says.
- §4 lists decisions the user already made. Do not revisit them.
- **Secrets.** Never print, log or commit a secret. Load `.env` with `set -a; source .env; set +a`. The Vercel and Wrangler CLIs read their tokens from the environment; do not pass tokens as flags. Checks that need a key run through the Python scripts in `backend/scripts/`, which read the environment, not through `curl` with the key on the command line.
- **Screenshots.** When a step says "inspect a screenshot", take it with Playwright, open the image, and look for overlapping elements, clipped text and unreadable contrast. Fix what you find before marking the step done.

**Which steps need which key**

If a key is missing from `.env`, add it to "Needs the user" in `PROGRESS.md`, skip only the steps below that need it, and do every other step in order.

| Key | Steps that cannot run without it |
|---|---|
| `TOMTOM_API_KEY` | M0.4 (checks 1, 2, 4), the live check in M4.4, M5.6, M6.5, M8.1 |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | M1.1 |
| `VERCEL_TOKEN` | M1.3, M1.4, and every redeploy (the last part of M4.4, M5.6, M6.5, M8.1) |
| GitHub login (`gh auth status`) | M1.2, M7.3, M8.2 |

## 1. What we are building

A web app where a truck driver enters origin, destination, departure date/time and load weight, and gets three route options. Each route is sampled for weather every 10, 25 or 50 miles at the time the truck would reach that point. Each sample is rated Low / Moderate / High / Severe / No Travel using the brief's wind, rain, snow and load rules. The app recommends one route, shows everything on a map, and overlays a weather heatmap for the trip corridor with a 0–48 hour slider.

**Definition of done**

1. The public URL loads, and a trip such as Chicago → Denver returns three routes, checkpoints, risk levels, ETAs, summaries, a recommendation and a working heatmap slider.
2. Every row of the requirement map in §13 has passing evidence recorded in `PROGRESS.md`.
3. Backend and frontend tests, linters and the production build pass locally and in CI.
4. The GitHub repository is public, contains no secrets, and its README has the live URL, setup steps and the walkthrough.

## 2. Before the build (the user does this)

Everything here is free and needs no credit card.

**2.1 TomTom API key (routing and geocoding)**
1. Open https://developer.tomtom.com and register with email and password. Verify the email.
2. Open the dashboard and go to the API keys page. Use the default key, or create one named `truck-routing` with **Routing API**, **Geocoding API** and **Search API** ticked.
3. Copy the key. It becomes `TOMTOM_API_KEY`.

**2.2 Vercel account and token (hosting)**
1. Sign up at https://vercel.com/signup on the Hobby plan (GitHub login or email).
2. Open https://vercel.com/account/settings/tokens, create a token named `truck-routing-deploy` scoped to your account, with an expiry at least 30 days away.
3. Copy the token. It becomes `VERCEL_TOKEN`.
4. Only if you belong to more than one Vercel team: note the team slug. It becomes `VERCEL_SCOPE`. Otherwise leave it empty.

**2.3 Cloudflare account and token (weather relay)**
1. Sign up at https://dash.cloudflare.com/sign-up and verify the email (deploys fail until you do).
2. In the dashboard open **Workers & Pages** once. Note the `something.workers.dev` subdomain it shows, and copy the **Account ID** from that page. It becomes `CLOUDFLARE_ACCOUNT_ID`.
3. Open **My Profile → API Tokens → Create Token**, choose the **Edit Cloudflare Workers** template, set Account Resources to your account and Zone Resources to All zones, then create it.
4. Copy the token. It becomes `CLOUDFLARE_API_TOKEN`.

**2.4 GitHub**
- The `gh` CLI on this machine is already logged in with `repo` and `workflow` scopes. Run `gh auth status` and check the active account is the one that should own the repository. If not, run `gh auth switch`.
- The builder will create a **public** repository named `weather-aware-truck-routing` under that account.

**2.5 Put the keys in `.env`**

Create `/Users/vaibhavithakur/truck-routing/.env` (already git-ignored) with:

```
TOMTOM_API_KEY=...
VERCEL_TOKEN=...
VERCEL_SCOPE=
CLOUDFLARE_API_TOKEN=...
CLOUDFLARE_ACCOUNT_ID=...
DJANGO_DEBUG=true
```

The builder will append three lines of its own during M1: `RELAY_URL`, `WEATHER_RELAY_KEY` and `PROD_DJANGO_SECRET_KEY`.

**2.6 Nothing to set up for:** Open-Meteo (weather), Photon (place suggestions), OpenFreeMap (map tiles). They need no account.

**2.7 Local tools (already present):** Node 25, npm 11, `uv` (it will install Python 3.12), `gh`. The build downloads a Chromium browser for tests (about 150 MB).

**2.8 After the build (optional):** if reviewers expect a recorded walkthrough, record one from the script in `docs/WALKTHROUGH.md`.

## 3. Third-party services and hosting

| Need | Choice | Why, in one line | Free-tier limit | Effect on the design |
|---|---|---|---|---|
| Routing | **TomTom Routing API v1** (`api.tomtom.com/routing/1/calculateRoute`) | The only no-card free API with a truck mode, vehicle weight, up to 5 alternatives with no distance cap, departure time, and travel time along the route | 20,000 requests/month, 5 per second | 1 to 5 requests per plan; routes cached 10 minutes; key stays on the server |
| Place suggestions | **Photon** (`photon.komoot.io`) | Free type-ahead search with no key; TomTom's type-ahead on its free Geocoding API was withdrawn | No key; "fair use", no published number | Called from Django, debounced, min 3 characters, cached; TomTom is the fallback |
| Geocoding fallback | **TomTom Geocoding API** (`/search/2/geocode`) | Same key as routing | 20,000 requests/month | Used only when Photon fails or returns nothing |
| Weather | **Open-Meteo forecast API** | Free, no key, hourly wind, gusts, rain and snowfall in mph and inches, 16-day horizon, up to 1,000 points per request | 600 weighted calls/minute, 5,000/hour, 10,000/day **per IP**; each point counts as 1 call | Caps of 120 sampling intervals per route and 150 heatmap cells keep one plan at 513 calls or fewer; per-point cache; 429 handling |
| Weather path | **Cloudflare Worker relay** | Open-Meteo's limit is shared by every app on a host's IP and its terms name Vercel; a Worker gets its own quota | 100,000 requests/day | Django calls the relay in production, Open-Meteo directly in local dev |
| Map | **MapLibre GL JS** with **OpenFreeMap** tiles | GPU rendering with a built-in heatmap layer; tiles need no key and have no request limit | None stated | Style URL is one setting, with an OpenStreetMap raster fallback |
| Hosting | **Vercel Hobby**, two projects (Django API, Vite frontend) | No card, wakes in seconds, detects Django from `manage.py`, deploys from the CLI with a token | 300 s function limit, 4.5 MB response limit, non-commercial use | Stateless API with no database; in-memory cache is best-effort; frontend proxies `/api/*` to the API project so there is no CORS |
| Code | **GitHub** public repo | Deliverable | — | CI with GitHub Actions |

**Considered and rejected**

- OpenRouteService: alternative routes are capped at 100 km.
- Mapbox: no truck profile; its geocoder may only be shown on Mapbox maps.
- HERE: truck routing is good, but the free terms could not be read. It is the backup if TomTom fails.
- Google: needs a card; truck routing is restricted access.
- Render: free services take about a minute to wake after 15 idle minutes, and pricing mentions a card check.
- Koyeb, Fly.io, Cloud Run: need a card.
- Tomorrow.io, OpenWeather, Pirate Weather, WeatherAPI.com: one point per call or small quotas.
- NWS: precipitation comes in 6-hour blocks, not hourly.

## 4. Key decisions

Decisions marked **(user)** were made by the user. Do not change them.

| # | Decision | Reason |
|---|---|---|
| D1 | **(user)** The form has a 10 / 25 / 50 mile selector, default 25 | Literal reading of the brief |
| D2 | **(user)** ETAs assume continuous driving, no rest breaks | Matches the brief; stated in the UI and README |
| D3 | **(user)** Wind risk uses `max(sustained wind, gust)` | Conservative; gusts tip trailers |
| D4 | **(user)** Free services only, no credit card | Constraint |
| D5 | **(user)** Production weather goes through a Cloudflare Worker relay | Avoids shared-IP rate limits |
| D6 | **(user)** Public GitHub repository | Reviewers need no invitation |
| D7 | Sampling steps up to the next allowed interval when a route would need more than 120 intervals, and the UI says so | Open-Meteo allows 600 points a minute. 10 miles is honoured up to 1,200 miles, 25 up to 3,000, 50 up to 6,000 |
| D8 | Weather is fetched at each checkpoint's own coordinates, not read off the heatmap grid | "Sample weather every N miles" should mean exactly that |
| D9 | A threshold value belongs to the higher level, except the No Travel line for rain and snow, which the table writes as "greater than" | Consistent with the wind column and safer |
| D10 | A checkpoint's level is the worst of its wind (after load rules), rain and snow levels | Standard worst-case reading |
| D11 | Each checkpoint represents the stretch of road halfway to its neighbours on each side | Miles per level then add up to the route length |
| D12 | No Travel miles are compared before Severe miles | The brief ranks Severe first but No Travel is worse; a route with No Travel should never beat one without |
| D13 | Average risk values within 0.05 of the best count as a tie, then travel time decides | The brief asks to balance risk and time; without a tolerance, time would almost never matter |
| D14 | If every route has No Travel miles, the app says travel is not advised and still names the least-exposed route | Honest and still useful |
| D15 | "Load weight" means cargo weight. TomTom is sent cargo + 35,000 lb (empty truck), capped at 80,000 lb | The brief's rules are about the load; road restrictions are about gross weight |
| D16 | No database. Everything is computed per request; caches are in memory | Nothing needs to persist; suits serverless hosting |
| D17 | Risk and recommendation logic lives only in Django, in pure functions with no HTTP or framework imports | One source of truth, easy to test, carries the 40% logic weight |
| D18 | Two API calls: `/api/plan` returns routes and risk, then `/api/heatmap` returns the heatmap | Routes appear sooner; each call stays small |
| D19 | The heatmap shows a continuous 0–1 severity built from the same thresholds, not the five discrete levels | Discrete levels would leave the map blank in ordinary weather |
| D20 | The slider's hour 0 is the departure time, floored to the hour | The forecast that matters is the one during the trip |
| D21 | MapLibre is driven directly through one controller object, with no React wrapper. Slider moves do not re-render React | Smoothness; fewer dependencies |
| D22 | Heatmap uses MapLibre's built-in `heatmap` layer on a grid evenly spaced in Web Mercator | Built-in and GPU-drawn; even spacing keeps colour independent of latitude and zoom |
| D23 | Suggestions are limited to North America and the UI uses miles, mph, lb and inches | The brief's units and rules are US trucking terms |
| D24 | Django 5.2 LTS on Python 3.12; React + TypeScript on Vite; Tailwind for styling | 5.2 is the long-term release; 3.12 is Vercel's default Python |
| D25 | Test fixtures for provider responses are hand-made, not recorded | TomTom's caching terms are unconfirmed; hand-made data is also deterministic |
| D26 | A plan either returns complete results or an error. There are no partial plans (for example routes without weather) | A route shown without risk could be mistaken for a safe one |
| D27 | Error messages are written once, in Django, in plain language. The frontend shows `error.message` as is | No duplicated wording |

## 5. Architecture

```
Browser (React + MapLibre)
   │  same-origin /api/*  (Vite proxy in dev, Vercel rewrite in prod)
   ▼
Django API (stateless)
   ├─ planner/views + serializers      HTTP, validation, error format
   ├─ planner/services                 orchestration
   ├─ planner/domain                   pure logic: geometry, checkpoints, risk, scoring, recommendation, corridor grid
   └─ planner/clients                  TomTom, Photon, Open-Meteo
         │                │                  │
         ▼                ▼                  ▼
      TomTom           Photon        Cloudflare Worker relay ──► Open-Meteo
```

**Plan request flow**

1. Validate the input.
2. Ask TomTom for truck routes (§9.1).
3. Choose the sampling interval (§6.4).
4. For each route, place checkpoints and compute each ETA.
5. Fetch hourly weather for all unique checkpoint coordinates (§9.3).
6. Classify each checkpoint, build risk-coloured segments and per-route summaries.
7. Rank the routes and write the recommendation.
8. Compute the heatmap grid points for the corridor and return everything.

**Heatmap request flow:** the frontend posts the grid points from step 8; Django fetches 49 hourly values per point, converts them to severity, and returns a points × 49 matrix.

**How the layers depend on each other**

- `domain` imports nothing from Django, `requests`, `clients` or `services`.
- `clients` import `domain.models` and `planner/errors.py` only.
- `services` are plain functions. They take the current time and the client functions as parameters with production defaults, for example `plan_trip(request, *, now, fetch_routes=tomtom.fetch_routes, fetch_hourly=open_meteo.fetch_hourly)`. Tests pass fakes and a fixed `now`; no time-freezing library is needed.
- `views` call `timezone.now()` once and pass it down.
- `planner/errors.py` defines `PlannerError(code, message, retry_after_s=None)` and one subclass per error code in §8. `planner/exceptions.py` maps them to HTTP responses.

## 6. Domain rules (exact)

### 6.1 Constants (`planner/domain/constants.py`)

| Name | Value |
|---|---|
| `METERS_PER_MILE` | 1609.344 |
| `KG_PER_LB` | 0.45359237 |
| `TRUCK_TARE_LB` / `MAX_GROSS_LB` | 35,000 / 80,000 |
| `MAX_LOAD_LB` | 80,000 |
| `ALLOWED_INTERVALS_MI` | (10, 25, 50) |
| `MAX_INTERVALS_PER_ROUTE` | 120 |
| `MAX_TRIP_HOURS` | 96 |
| `MAX_DEPART_AHEAD_DAYS` / `DEPART_PAST_GRACE_MIN` | 10 / 60 |
| `AVG_RISK_TIE_TOLERANCE` | 0.05 |
| `HEATMAP_HOURS` / `HEATMAP_MAX_CELLS` / `HEATMAP_BUFFER_MI` | 48 / 150 / 30 |
| `ROUTE_MAX_POINTS` | 3,000 |
| `WEATHER_CHUNK` | 300 |
| `WEATHER_CACHE_TTL_S` / `ROUTE_CACHE_TTL_S` / `SUGGEST_CACHE_TTL_S` | 1800 / 600 / 600 |

### 6.2 Risk levels

`low` = 0, `moderate` = 1, `high` = 2, `severe` = 3, `no_travel` = 4. These strings are the identifiers everywhere (API, TypeScript, CSS). The number is the level's score.

### 6.3 Classification

Inputs per checkpoint: `wind_mph`, `gust_mph`, `rain_in_hr`, `snow_in_hr`, `load_lb` (cargo weight, D15). The only rounding before comparison is on the rain sum (§6.5).

`effective_wind = max(wind_mph, gust_mph)`. In the table, `w` is the effective wind.

| Factor | low | moderate | high | severe | no_travel |
|---|---|---|---|---|---|
| Wind (mph) | w < 25 | 25 ≤ w < 35 | 35 ≤ w < 45 | 45 ≤ w < 55 | w ≥ 55 |
| Rain (in/hr) | r < 0.10 | 0.10 ≤ r < 0.25 | 0.25 ≤ r < 0.50 | 0.50 ≤ r ≤ 1.00 | r > 1.00 |
| Snow (in/hr) | s < 0.5 | 0.5 ≤ s < 1.0 | 1.0 ≤ s < 2.0 | 2.0 ≤ s ≤ 3.0 | s > 3.0 |

Load rules, applied to the wind level:

- L1: w ≥ 55 → `no_travel` for any load (already in the table).
- L2: 45 ≤ w < 55 and `load_lb` > 30,000 → `no_travel`.
- L3: 35 ≤ w < 45 and `load_lb` > 40,000 → `severe`.

Checkpoint level = the worst of wind level (after load rules), rain level and snow level. The result also records each factor's level (the wind level is the one after load rules) and which load rule changed the wind level: `"L2"`, `"L3"` or `null`.

### 6.4 Checkpoints and ETAs

- Route distance `T` in miles comes from TomTom's `lengthInMeters`.
- **Checkpoint miles** for interval `I`: every `k × I` (k = 0, 1, 2, …) that is less than `T − 0.5`, then `T` itself. A route always has an origin checkpoint (mile 0) and a destination checkpoint (mile `T`).
- **Interval choice.** Let `L` be the distance of the longest route in the plan, by miles. Use the driver's requested interval if `ceil(L / I) ≤ 120`. Otherwise use the smallest allowed interval larger than the requested one that satisfies it. If 50 does not satisfy it, raise `route_too_long`. All routes in a plan use the same interval.
- **Position at a mile.** Compute cumulative haversine distance along the full-detail geometry, scale it so the total equals `T`, find the segment containing the mile, and interpolate latitude and longitude linearly inside it.
- **Travel time at a mile.** Piecewise-linear interpolation over the route's progress knots, a list of (distance, travel time) pairs built in §9.1. The first knot is always (0, 0) and the last is always (route length, route duration).
- `eta = depart_at + travel time`. No rest breaks (D2). The origin's ETA is `depart_at`; the destination's ETA equals the route's `arrive_at`.
- If any route's duration is over 96 hours, raise `route_too_long`.

### 6.5 Weather at a checkpoint

- Take the ETA and round it **up** to the next full hour `H` (unchanged if already on the hour). Use the hourly values whose timestamp equals `H`. Open-Meteo's rain, showers, snowfall and gust values cover the hour ending at `H`, which is the hour containing the ETA. Find `H` by its timestamp in the series; if it is not there, raise `weather_unavailable`.
- `rain_in_hr = round(rain + showers, 4)`. The rounding only removes floating-point noise from the sum.
- `snow_in_hr = snowfall` (inches of snow, not water). `wind_mph = wind_speed_10m`. `gust_mph = wind_gusts_10m`.
- Missing values: a null rain, showers or snowfall counts as 0. A null gust uses the sustained wind, and a null sustained wind uses the gust. If both wind values are null, raise `weather_unavailable`.

### 6.6 Segments and route summary

- Checkpoint `j` at mile `m_j` owns the stretch from the midpoint with its previous neighbour to the midpoint with its next neighbour. The first checkpoint's stretch starts at 0 and the last one's ends at `T`.
- `miles_by_level` sums stretch lengths per level. Before rounding, the five numbers add up to `T`.
- `average_risk = Σ(score × stretch miles) / T`, a number from 0 to 4.
- `worst_level` is the highest level of any checkpoint. `max_wind_mph`, `max_gust_mph`, `max_rain_in_hr` and `max_snow_in_hr` are the largest checkpoint values.
- **Simplified geometry.** Simplify each route with Douglas–Peucker to at most 3,000 points: start at a 20 m tolerance and double it until the result fits. Measure perpendicular distance in metres on a flat projection (`x = R × lon × cos(mean latitude)`, `y = R × lat`, angles in radians). Each kept point keeps the mile it had in the full geometry. All distance and ETA maths uses the full geometry; the simplified one is only for drawing.
- **Map segments.** Merge neighbouring stretches that have the same level. A segment has a level, a start mile, an end mile, and coordinates: the position at the start mile (§6.4), then every simplified point whose mile lies strictly between the two, then the position at the end mile. Neighbouring segments therefore share their boundary point and join without gaps.
- `bbox` is `[west, south, east, north]` of the simplified geometry.

### 6.7 Recommendation

Compare on whole numbers so floating-point noise cannot change a result: miles as tenths of a mile (`round(miles × 10)`) and average risk as thousandths (`round(average_risk × 1000)`). The 0.05 tolerance is then 50 thousandths. To pick the best route from a set:

1. Keep the routes with the fewest `no_travel` miles.
2. Of those, keep the routes with the fewest `severe` miles.
3. Of those, keep the routes with the fewest `high` miles.
4. Of those, keep the routes whose average risk is at most the lowest average risk plus 0.05 (a difference of exactly 0.05 still counts as a tie).
5. Of those, pick the smallest `duration_s`. If still tied, pick the one that comes first in route order (A before B before C).

**`decided_by`** is the name of the first step after which exactly one route was left: `no_travel_miles`, `severe_miles`, `high_miles`, `average_risk`, `duration`, or `provider_order` when step 5's tie-break was needed. If the plan has only one route, it is `only_route`.

**Ranks.** The winner is rank 1. Remove it and repeat the procedure on the rest for rank 2, then rank 3. `recommended` is true only for rank 1.

**`status`:** `no_travel` if the winner has any No Travel miles; otherwise `caution` if it has any Severe or High miles; otherwise `ok`.

**`headline`** (exact text, `{id}` is the route letter, `{n}` is High + Severe miles formatted like other miles):

| Status | Headline |
|---|---|
| `ok` | `Route {id} is recommended` |
| `caution` | `Route {id} is recommended, with High or Severe conditions on {n} miles` |
| `no_travel` | `Travel is not advised at this departure time. Route {id} is the least exposed.` |

**`reasons`** is a list of strings, one per criterion, in the order of steps 1 to 5, stopping after the deciding criterion:

- Format: `{label}: A {value}, B {value}, C {value}` for the routes that exist.
- Labels: `No Travel miles`, `Severe miles`, `High miles`, `Average risk (0–4)`, `Travel time`.
- Leave out the `No Travel miles` line when every route has 0.
- Miles show at most one decimal with no trailing `.0` (`0`, `25`, `12.5`). Average risk shows two decimals. Travel time shows as `12 h 05 min`.
- For `provider_order`, list all lines and add `All criteria are tied, so the routing service's first choice is used.`
- For `only_route`, the list is `["Only one route was found."]`.

### 6.8 Heatmap severity

A continuous version of §6.3 so that ordinary weather is visible. Inputs are the same four values plus `load_lb`, with wind taken as `max(wind, gust)` and rain as `rain + showers`.

- Each factor maps to a score from 0 to 4 by straight lines between these points, capped at 4:
  - Wind: 0→0, 25→1, 35→2, 45→3, 55→4.
  - Rain: 0→0, 0.10→1, 0.25→2, 0.50→3, 1.00→4.
  - Snow: 0→0, 0.5→1, 1.0→2, 2.0→3, 3.0→4.
- Load rules on the wind score: if 35 ≤ w < 45 and load > 40,000, add 1. If 45 ≤ w < 55 and load > 30,000, the score is 4.
- `severity = max(wind, rain, snow scores) / 4`, rounded to 2 decimals.
- Missing values: a null precipitation value counts as 0; a null wind or gust uses the other; if both are null the wind score is 0. The heatmap never fails because of a null.

### 6.9 Corridor grid

All lengths here are Web Mercator metres unless stated. Web Mercator: `x = R × lon`, `y = R × ln(tan(π/4 + lat/2))`, `R = 6378137`, angles in radians.

- Project the simplified geometries of all routes in the plan.
- Use a square grid of spacing `s`. Cell `(ix, iy)` covers `x` from `ix × s` to `(ix + 1) × s` and the same for `y`. Its centre is `((ix + 0.5) × s, (iy + 0.5) × s)`.
- Step along each route so that samples are at most `s / 2` apart. For each sample at latitude `lat`:
  - always include the cell that contains the sample;
  - let `b = max(30 × 1609.344 / cos(lat), s)`, which is 30 ground miles converted to Mercator metres at that latitude;
  - include every cell whose centre is within `b` of the sample.
- Start at `s` = 8,000 and multiply by 1.2 until the corridor has at most 150 cells.
- Return cell centres converted back to `[lat, lon]`, rounded to 3 decimals, sorted by `iy` ascending then `ix` ascending, plus `cell_size_m = s`.
- The heatmap's `start` is `depart_at` floored to the hour (D20).

## 7. Data model

There is no database (D16). The model is a set of frozen dataclasses in `planner/domain/models.py`:

| Type | Fields |
|---|---|
| `RiskLevel` | ordered enum: `LOW`, `MODERATE`, `HIGH`, `SEVERE`, `NO_TRAVEL`, with `.score` (0–4) and `.value` (the string in §6.2) |
| `Place` | `label`, `lat`, `lon` |
| `TripRequest` | `origin`, `destination`, `depart_at` (aware UTC, already replaced by "now" if it had passed), `load_lb`, `interval_mi` |
| `RawRoute` | `points` [(lat, lon)], `length_m`, `duration_s`, `traffic_delay_s`, `progress` [(distance_m, time_s)] as normalised in §9.1 |
| `WeatherSample` | `wind_mph`, `gust_mph`, `rain_in_hr`, `snow_in_hr` |
| `HourlySeries` | `times` (UTC hour timestamps), and lists of the same length: `wind_mph`, `gust_mph`, `rain_in_hr` (already `rain + showers`), `snow_in_hr`. Wind and gust entries may be `None`; precipitation nulls are already 0. Method `sample_at(hour)` applies §6.5 and returns a `WeatherSample` |
| `RiskAssessment` | `level`, `wind_level`, `rain_level`, `snow_level`, `load_rule` |
| `Checkpoint` | `index`, `mile`, `lat`, `lon`, `eta`, `weather`, `risk` |
| `Segment` | `level`, `from_mi`, `to_mi`, `coordinates` [[lon, lat]] |
| `RouteSummary` | `miles_by_level`, `average_risk`, `worst_level`, `max_wind_mph`, `max_gust_mph`, `max_rain_in_hr`, `max_snow_in_hr` |
| `RoutePlan` | `id` ("A", "B", "C"), `distance_mi`, `duration_s`, `arrive_at`, `traffic_delay_s`, `bbox`, `checkpoints`, `segments`, `summary`, `rank`, `recommended` |
| `Recommendation` | `route_id`, `status`, `decided_by`, `headline`, `reasons` |
| `HeatmapGrid` | `start`, `hours`, `cell_size_m`, `points` [[lat, lon]] |
| `TripPlan` | `trip`, `sampling`, `routes`, `recommendation`, `heatmap`, `warnings` |

Caches (Django `LocMemCache`, lost on restart, never required for correctness). Only successful results are cached.

| Key | Value | TTL |
|---|---|---|
| `route:{olat},{olon}:{dlat},{dlon}:{depart hour}:{gross kg}` with coordinates at 4 decimals and the departure floored to the UTC hour | list of `RawRoute` after the fallback steps | 10 min |
| `om:{lat3}:{lon3}:{first hour}:{last hour}` | `HourlySeries` | 30 min |
| `suggest:{query, trimmed and lower-cased}` | suggestion list and source | 10 min |

## 8. API contract

JSON, snake_case, UTC ISO-8601 timestamps ending in `Z` with whole seconds. No trailing slashes (`APPEND_SLASH = False`).

**Rounding in responses:** coordinates 5 decimals (heatmap points 3); miles 1 decimal; wind and gust 1 decimal; rain and snow 3 decimals; average risk 3 decimals; severity 2 decimals; durations whole seconds.

### `GET /api/health`
`200 {"status": "ok", "time": "2026-12-08T20:00:00Z"}`

### `GET /api/geocode/suggest?q=chic`
`q` is trimmed and must be 3–120 characters, otherwise `400 invalid_request`. At most 6 results. No matches is `200` with an empty list. `source` is `"photon"` or `"tomtom"`.
```json
{"query": "chic", "source": "photon",
 "results": [{"label": "Chicago, Illinois, United States", "lat": 41.87556, "lon": -87.62442}]}
```

### `POST /api/plan`
Request:
```json
{"origin": {"label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244},
 "destination": {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9849},
 "depart_at": "2026-12-08T14:00:00-06:00",
 "load_lb": 42000,
 "interval_mi": 25}
```

Validation (all failures are `400 invalid_request` unless stated):

- `origin` and `destination`: `label` is a non-empty string of at most 200 characters; `lat` is −90 to 90; `lon` is −180 to 180.
- Origin and destination must be more than 1 mile apart (haversine), otherwise `400 same_location`.
- `depart_at` is an ISO-8601 string that includes a UTC offset or `Z`.
  - More than 60 minutes before the server's current time: rejected.
  - Up to 60 minutes before the current time: replaced by the current time, and the warning "The departure time had passed, so the trip is planned from now." is added.
  - More than 10 days after the current time: rejected.
- `load_lb` is an integer from 0 to 80,000.
- `interval_mi` is 10, 25 or 50.

Response `200`:
```json
{"trip": {"origin": {"label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244},
          "destination": {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9849},
          "depart_at": "2026-12-08T20:00:00Z",
          "load_lb": 42000, "gross_weight_lb": 77000},
 "sampling": {"requested_interval_mi": 25, "interval_mi": 25, "adjusted": false, "reason": null},
 "routes": [{
   "id": "A", "rank": 1, "recommended": true,
   "distance_mi": 1003.4, "duration_s": 54120, "arrive_at": "2026-12-09T11:02:00Z",
   "traffic_delay_s": 420, "bbox": [-104.99, 39.73, -87.62, 41.88],
   "summary": {"miles_by_level": {"low": 880.2, "moderate": 98.2, "high": 25.0, "severe": 0.0, "no_travel": 0.0},
               "average_risk": 0.148, "worst_level": "high",
               "max_wind_mph": 22.4, "max_gust_mph": 38.2, "max_rain_in_hr": 0.12, "max_snow_in_hr": 0.0},
   "segments": [{"level": "low", "from_mi": 0.0, "to_mi": 37.5, "coordinates": [[-87.6244, 41.8756]]}],
   "checkpoints": [{
     "index": 0, "mile": 0.0, "lat": 41.8756, "lon": -87.6244, "eta": "2026-12-08T20:00:00Z",
     "weather": {"wind_mph": 12.3, "gust_mph": 21.0, "effective_wind_mph": 21.0,
                 "rain_in_hr": 0.0, "snow_in_hr": 0.0},
     "risk": {"level": "low", "score": 0, "wind_level": "low", "rain_level": "low",
              "snow_level": "low", "load_rule": null}}]}],
 "recommendation": {"route_id": "A", "status": "caution", "decided_by": "severe_miles",
                    "headline": "Route A is recommended, with High or Severe conditions on 25 miles",
                    "reasons": ["Severe miles: A 0, B 25, C 50"]},
 "heatmap": {"start": "2026-12-08T20:00:00Z", "hours": 48, "cell_size_m": 24000,
             "points": [[41.875, -87.624]]},
 "warnings": []}
```

Notes on the response:

- `trip.depart_at` is the time actually used. `gross_weight_lb = min(load_lb + 35000, 80000)`.
- `routes` are in route order A, B, C, not rank order. There are 1 to 3 of them.
- `sampling.reason` is null unless `adjusted` is true. Then it is: `This trip is {miles} miles long, so weather is sampled every {interval_mi} miles instead of {requested_interval_mi}. The free weather service limits how many points one trip can use.`
- `warnings` is a list of strings. The two possible warnings are the departure warning above and `Only {n} distinct route(s) were found for this trip.`
- `heatmap.points` has 1 to 150 entries, each `[lat, lon]`. `cell_size_m` is in Web Mercator metres.

### `POST /api/heatmap`
Request: `{"start": "2026-12-08T20:00:00Z", "hours": 48, "load_lb": 42000, "points": [[41.875, -87.624]]}`

Validation: `start` is on the hour, no more than 2 hours before the current time and no more than 11 days after it; `hours` is exactly 48; `load_lb` is 0 to 80,000; `points` has 1 to 150 `[lat, lon]` pairs in range.

Response `200`: `{"start": "...Z", "hours": 48, "times": [49 timestamps], "severity": [[49 numbers from 0 to 1], ...]}`. `times[k] = start + k hours`. `severity[i][k]` is for `points[i]` using the hourly values stamped `times[k]`.

### Errors
All errors: `{"error": {"code": "...", "message": "...", "details": {}, "retry_after_s": null}}`. `details` is filled only for `invalid_request` (field name → message). `retry_after_s` is an integer or null. `message` is the text shown to the user (D27).

| HTTP | `code` | When | `message` |
|---|---|---|---|
| 400 | `invalid_request` | Validation failed | `Please check the highlighted fields.` |
| 400 | `same_location` | Origin and destination within 1 mile | `Origin and destination are the same place.` |
| 404 / 405 | `not_found` / `method_not_allowed` | Unknown path or wrong method | `Not found.` / `Method not allowed.` |
| 422 | `no_route_found` | TomTom found no truck route | `No truck route was found between these places.` |
| 422 | `route_too_long` | Over 6,000 miles or over 96 hours | `This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving.` |
| 429 | `rate_limited` | This API's own throttle; `retry_after_s` set | `Too many requests. Please wait a moment and try again.` |
| 500 | `internal_error` | Unhandled exception | `Something went wrong on our side. Please try again.` |
| 502 | `routing_unavailable` | TomTom error | `The routing service is unavailable right now. Please try again shortly.` |
| 502 | `weather_unavailable` | Open-Meteo error or missing data | `The weather service is unavailable right now. Please try again shortly.` |
| 502 | `geocoding_unavailable` | Both suggestion providers failed | `Place search is unavailable right now. Please try again shortly.` |
| 503 | `routing_rate_limited` | TomTom 429; `retry_after_s` 60 | `The routing service is busy. Please try again in a minute.` |
| 503 | `weather_rate_limited` | Open-Meteo 429; `retry_after_s` set | `The weather service is busy. Please try again shortly.` |
| 504 | `upstream_timeout` | A provider timed out | `A data provider took too long to answer. Please try again.` |

**Throttle** (DRF `ScopedRateThrottle`): `plan` 30/min, `heatmap` 30/min, `suggest` 300/min. Behind the Vercel rewrite every visitor may appear as one IP, so treat these as limits for the whole app, not per person.

## 9. Provider details

Each client has hand-made fixtures in `planner/tests/fixtures/` shaped like the samples below.

### 9.1 TomTom routing

```
GET https://api.tomtom.com/routing/1/calculateRoute/{olat},{olon}:{dlat},{dlon}/json
  key=<TOMTOM_API_KEY>
  maxAlternatives=2
  travelMode=truck
  vehicleCommercial=true
  vehicleWeight=<kg, integer>
  departAt=<for example 2026-12-08T20:00:00+00:00>
  traffic=true
  routeType=fastest
  routeRepresentation=polyline
  extendedRouteRepresentation=distance
  extendedRouteRepresentation=travelTime
```

- Coordinates in the path are rounded to 5 decimals. Build the query from a list of pairs so the repeated parameter is kept and `+` is encoded.
- Omit `departAt` when the departure is less than 5 minutes after the current time (TomTom rejects past times).
- `vehicleWeight = round(min(load_lb + 35000, 80000) × 0.45359237)`.

Response shape (success, then error):
```json
{"routes": [{
  "summary": {"lengthInMeters": 1614800, "travelTimeInSeconds": 54120, "trafficDelayInSeconds": 420},
  "legs": [{"points": [{"latitude": 41.8756, "longitude": -87.6244}]}],
  "progress": [{"pointIndex": 0, "travelTimeInSeconds": 0, "distanceInMeters": 0}]}]}
```
```json
{"detailedError": {"code": "NO_ROUTE_FOUND", "message": "No valid route could be found."}}
```

- Per route read `summary.lengthInMeters`, `summary.travelTimeInSeconds`, `summary.trafficDelayInSeconds` (0 if absent), and all `legs[].points[]` joined in order.
- **Progress knots.** `progress` may hold an entry for only some points. Turn it into (distance in metres, time in seconds) pairs:
  1. Use `distanceInMeters` when present. When it is absent, use the scaled cumulative geometry distance at `pointIndex` (§6.4).
  2. Sort by distance and drop any knot whose time is lower than the previous knot's.
  3. Make sure the first knot is (0, 0).
  4. Make sure the last knot is (`lengthInMeters`, `travelTimeInSeconds`): replace the last knot if it is within 1 m of the route length, otherwise append.
  5. If `progress` is missing or empty, the knots are (0, 0) and (`lengthInMeters`, `travelTimeInSeconds`).
- **Route order.** TomTom returns the best route first. Keep that order, append any fallback routes in the order they were found, and label the final list A, B, C.
- **Fewer than 3 routes.** Make single-route requests (`maxAlternatives=0`, other parameters unchanged) in this order until there are 3: `avoid=tollRoads`; then `routeType=short`; then `routeType=eco`. Accept a candidate only if it is not a duplicate of any route already accepted. If a candidate request fails or times out, skip it; it never fails the plan.
- **Duplicate test.** For both routes take the positions at 5%, 10%, … 95% of their own length (19 pairs). The routes are duplicates if at least 18 of the 19 pairs are within 1 mile of each other.
- If there are still fewer than 3, return what exists and add the "Only {n} distinct route(s)…" warning.
- **Timeouts.** 30 s for the main request, 15 s for each fallback candidate. If the main request times out or returns `COMPUTE_TIME_LIMIT_EXCEEDED`, retry once with `maxAlternatives=0` and then run the fewer-than-3 steps. If that retry also fails, raise `upstream_timeout`.
- **Errors.** Decide by `detailedError.code` when the body has one, whatever the HTTP status: `NO_ROUTE_FOUND` or `MAP_MATCHING_FAILURE` → `no_route_found`. Otherwise HTTP 429 → `routing_rate_limited`; anything else that is not 200 → `routing_unavailable`.
- **Key safety.** The key is in the query string. Never log a request URL. Catch `requests` exceptions and raise a `PlannerError` whose message does not contain the URL.

### 9.2 Place suggestions

Photon request: `GET https://photon.komoot.io/api/?q=<q>&limit=6&lang=en&bbox=-168,14,-52,72`, timeout 3 s, header `User-Agent: truck-routing-demo/1.0`.

Photon response shape:
```json
{"type": "FeatureCollection", "features": [{
  "geometry": {"type": "Point", "coordinates": [-87.6244, 41.8756]},
  "properties": {"name": "Chicago", "state": "Illinois", "country": "United States", "countrycode": "US"}}]}
```

- Coordinates are `[lon, lat]`.
- Label: join with `", "` the distinct non-empty values of `name`, `city`, `state`, `country`, in that order. If `name` is missing, use `housenumber` and `street` joined by a space in its place.
- Drop results with an empty label, drop repeated labels, keep at most 6.

TomTom fallback: `GET https://api.tomtom.com/search/2/geocode/{url-encoded q}.json?key=…&limit=5&countrySet=US,CA,MX`, timeout 5 s. Do **not** send `typeahead`; TomTom rejects it.
```json
{"results": [{"address": {"freeformAddress": "Denver, CO", "countryCode": "US"},
              "position": {"lat": 39.7392, "lon": -104.9849}}]}
```

Which provider answers:

| Photon | TomTom | Result |
|---|---|---|
| Returns 1 or more results | not called | `200`, source `photon` |
| Returns nothing, errors or times out | Returns 0 or more results | `200`, source `tomtom` (the list may be empty) |
| Returns nothing | Errors or times out | `200`, empty list, source `photon` |
| Errors or times out | Errors or times out | `502 geocoding_unavailable` |

### 9.3 Open-Meteo

```
POST {base}/v1/forecast        (form-encoded body)
  latitude=<comma list>
  longitude=<comma list>
  hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall
  wind_speed_unit=mph
  precipitation_unit=inch
  timeformat=unixtime
  timezone=GMT
  start_hour=<first hour, for example 2026-12-08T20:00>
  end_hour=<last hour, same format>
```

Response shape (an array with one object per point, in request order; a one-point request returns a single object, so wrap it in a list):
```json
[{"latitude": 41.875, "longitude": -87.625,
  "hourly": {"time": [1796760000, 1796763600],
             "wind_speed_10m": [12.3, 13.0], "wind_gusts_10m": [21.0, 22.4],
             "rain": [0.0, 0.004], "showers": [0.0, 0.0], "snowfall": [0.0, 0.0]}}]
```
An error body is `{"error": true, "reason": "..."}`.

- **Base URL.** `base` is the `OPEN_METEO_BASE_URL` setting, default `https://api.open-meteo.com`. In production it is the relay URL (for example `https://truck-weather-relay.example.workers.dev`, no trailing slash).
- **Relay key.** When `base` is not `https://api.open-meteo.com`, send the header `X-Relay-Key: <WEATHER_RELAY_KEY>`. Never send that header to `api.open-meteo.com`.
- **Points.** Round coordinates to 3 decimals and remove duplicates. Each checkpoint or grid cell reads its series by its own rounded coordinate.
- **Windows.** Plan: first hour = `depart_at` floored to the hour; last hour = the latest checkpoint ETA rounded up to the hour. Heatmap: first hour = `start`; last hour = `start + 48 h` (49 values).
- **Chunks.** At most 300 points per request. Send requests one after another, never in parallel (Open-Meteo processes one request at a time per client and rejects more than 5 waiting).
- **Cost.** Five variables and a window under 14 days cost exactly 1 call per point.
- **Cache.** Look up each point first and request only the missing ones.
- **Timeout** 20 s → `upstream_timeout`.
- **429.** Read `Retry-After`. If it is 3 seconds or less, wait that long and retry once. Otherwise raise `weather_rate_limited` with that number (60 if the header is missing).
- **Relay failure.** When `base` is the relay and the request fails with a connection error, a 5xx or a 403, retry it once directly against `https://api.open-meteo.com` (without the relay header).
- **Other failures** (including a 400 with `"error": true` after the POST fallback in §9.6) → `weather_unavailable`.

### 9.4 Weather relay (Cloudflare Worker)

About 20 lines of JavaScript in `relay/src/index.js`, using the module form (`export default { async fetch(request, env) { … } }`).

- `GET /health` → `200` with body `ok`.
- Any path other than `/v1/forecast`, or any method other than GET or POST → `404`.
- Missing or wrong `X-Relay-Key` header (compared with the `RELAY_KEY` secret in `env`) → `403`.
- Otherwise forward the method, query string, body and `Content-Type` to `https://api.open-meteo.com/v1/forecast` and return the upstream response unchanged, including its status and rate-limit headers.

`relay/wrangler.jsonc` needs `name` (`truck-weather-relay`), `main` (`src/index.js`) and `compatibility_date` (the build date).

Open-Meteo counts Cloudflare Worker traffic per Worker (by the `CF-Worker` header), so the relay has its own 600/min and 10,000/day.

### 9.5 Environment variables

| Name | Where | Meaning |
|---|---|---|
| `TOMTOM_API_KEY` | `.env`, Vercel API project | TomTom key |
| `DJANGO_DEBUG` | `.env` (`true`), Vercel (`false`) | Django debug flag |
| `DJANGO_SECRET_KEY` | Vercel API project only | Set from `PROD_DJANGO_SECRET_KEY`. Locally, settings use a fixed development value when debug is on, and refuse to start without the variable when debug is off |
| `OPEN_METEO_BASE_URL` | Vercel API project only | Set from `RELAY_URL`. **Leave it out of `.env`** so local runs call Open-Meteo directly |
| `WEATHER_RELAY_KEY` | `.env`, Vercel API project, and the Worker secret `RELAY_KEY` | Shared secret for the relay, generated in M1.1 |
| `RELAY_URL` | `.env` only | The Worker's URL, written in M1.1, read by `scripts/deploy.sh` |
| `PROD_DJANGO_SECRET_KEY` | `.env` only | Generated in M1.3, read by `scripts/deploy.sh` |
| `VERCEL_TOKEN`, `VERCEL_SCOPE` | `.env` only | Vercel CLI login; pass `--scope "$VERCEL_SCOPE"` only when it is not empty |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | `.env` only | Wrangler login |
| `VITE_MAP_STYLE_URL` | optional, frontend build | Overrides the basemap style |
| `VITE_E2E` | set to `1` by the browser tests | Blank basemap and the `window.__truckMap` test hook |
| `E2E_BASE_URL` | set for live browser tests | The live site's URL |

### 9.6 Pre-approved fallbacks

| If this happens | Do this |
|---|---|
| TomTom rejects the repeated `extendedRouteRepresentation` | Request `travelTime` only; knot distances come from the geometry (§9.1 rule 1) |
| TomTom `progress` is missing | Constant-speed ETAs (§9.1 rule 5) |
| Open-Meteo rejects POST (4xx other than 429) | Send the same parameters as GET query strings, at most 100 points per request, in sequence |
| Photon rejects the `bbox` parameter | Drop it and keep only results whose `countrycode` is US, CA or MX |
| Photon is unusable in M0.4 | Use TomTom geocode alone for suggestions |
| `npm create vite` asks questions | Run `npm create vite@latest -- --help` and use its non-interactive flags |
| A Vercel or Wrangler command or flag in this plan is rejected | Read that command's `--help` and use the current equivalent |
| Vercel does not detect Django | Add `backend/vercel.json` with `builds: [{src: "config/wsgi.py", use: "@vercel/python"}]` and a catch-all route to it, and expose `app = application` in `wsgi.py` |
| The API's production URL returns 401 or a Vercel login page | Turn deployment protection off: `PATCH https://api.vercel.com/v9/projects/<project name>` with body `{"ssoProtection": null}` and the token as a bearer header (add `?teamId=` if a scope is set). If that fails, add it to "Needs the user" |
| The OpenFreeMap style fails to load | Switch to the built-in raster style using `https://tile.openstreetmap.org/{z}/{x}/{y}.png` with OSM attribution |
| `maplibre-gl@5` cannot be installed | Use the latest version and follow its bundler setup notes |
| Vitest refuses Node 25 | Install the newest Vitest major whose `engines` accepts it |
| Repo name is taken | Use `weather-aware-truck-routing-app` |
| A Vercel project name is taken | Add `-app` to the name |
| Headless Chromium cannot create a WebGL context | Launch with software GL flags (`--use-angle=swiftshader`, `--enable-unsafe-swiftshader`) |

Stop and write under "Blocked" if: TomTom refuses `travelMode=truck` on the free key; Vercel cannot run Django even with the fallback; the relay cannot be deployed; or the relay does not get its own Open-Meteo quota (M1.1).

## 10. Frontend design

### 10.1 Layout

- The page title is "Weather-Aware Truck Routing".
- The map fills the window.
- **1024 px and wider:** a 400 px panel on the left, full height, scrolling inside itself.
- **Narrower than 1024 px:** the panel is a sheet fixed to the bottom, 45% of the window height when open, scrolling inside itself. A handle button at its top collapses it to 56 px and opens it again. The forecast slider sits just above the sheet.
- Panel, top to bottom: title; trip form; notices; recommendation banner; route cards; checkpoint table for the selected route; attribution line.
- Over the map: legend (top right), forecast slider (bottom centre), route badges, origin and destination pins.
- Default view: centre `[-98.5, 39.8]`, zoom 3.6.

### 10.2 Components

| Component | Behaviour |
|---|---|
| `TripForm` | Origin and destination inputs; `datetime-local` (min now, max now + 10 days, default the next quarter hour); load in lb (number input, 0–80,000, step 500, default 30,000); 10 / 25 / 50 segmented control (default 25); "Plan trip" button. Inline validation messages. The `datetime-local` value is converted to ISO-8601 with the browser's UTC offset for that date |
| `LocationInput` | ARIA combobox. Calls suggest after 250 ms without typing and 3 or more characters, cancels stale requests, arrow keys and Enter select. If text was typed but nothing picked, submit first resolves it to the first suggestion; if there is none, it shows "Choose a place from the list" |
| `RecommendationBanner` | Headline, the reasons list, and a distinct style for `ok`, `caution`, `no_travel` |
| `RouteCard` | Letter; "Recommended" tag on rank 1; duration; distance; arrival time; a stacked bar of miles by level with the numbers written out; "Avg risk 0.15 (0–4)"; worst level. Click selects the route |
| `CheckpointTable` | For the selected route: mile, ETA, wind / gust, rain, snow, level. Clicking a row opens that checkpoint's popup on the map |
| `ForecastSlider` | Range input 0–48, step 1; label such as "+12 h · Wed 9 Dec, 8:00 AM"; play / pause; heatmap on / off. Disabled until the heatmap has loaded. If the heatmap request fails it shows "Heatmap unavailable" with a Retry button; the routes stay on screen |
| `Legend` | Five level colours with names, and the heatmap ramp labelled calm → No Travel |
| `Notices` | `sampling.reason` when set; every string in `warnings`; always "ETAs assume continuous driving with no rest breaks." |
| `Attribution` | "Routes © TomTom · Weather data by Open-Meteo.com · Place search by Photon", with "Open-Meteo.com" linking to https://open-meteo.com/. Map attribution comes from MapLibre's own control |

Level colours: low `#2e9e5b`, moderate `#f2c230`, high `#f28c28`, severe `#d7352b`, no_travel `#7b2d8e`. Always show the level name beside the colour.

Times are shown in the browser's time zone with its abbreviation.

**App state** (`useTripPlan`, `useHeatmap`)

- Plan state: `idle` → `loading` → `ready` or `error`. A new submit cancels the request in flight.
- On `ready`: the recommended route is selected; the app posts `/api/heatmap` with `plan.heatmap.start`, `hours`, `points` and `trip.load_lb`.
- Heatmap state: `idle` → `loading` → `ready` or `error`, independent of the plan state. A heatmap response for an older plan is ignored.
- On an error with `retry_after_s`: show the message with a countdown and retry once automatically when it reaches zero (cap the wait at 60 s). If the retry fails, show the message with a Retry button.
- On a failed fetch with no response: "Could not reach the server. Check your connection and try again."

### 10.3 Map layers (bottom to top)

Sources: `heat` (points), `routes` (one line feature per segment, properties `route_id`, `level`), `checkpoints` (one point per checkpoint, properties `route_id`, `index`, `level`, `eta_label` such as "3:45 PM").

1. Basemap: `https://tiles.openfreemap.org/styles/positron`, overridable with `VITE_MAP_STYLE_URL`.
2. `heatmap`: inserted before the basemap's first symbol layer so place names stay readable. If the style has no symbol layer, it goes directly under `routes-hit`.
3. `routes-hit`: 18 px transparent lines. Clicking one selects that route.
4. `routes-unselected`: segments of the other routes, 4 px, 55% opacity, coloured by level.
5. `routes-selected-casing` and `routes-selected`: white 9 px under coloured 6 px.
6. `checkpoints-unselected` (radius 3, 60% opacity) and `checkpoints-selected` (radius 6, white 2 px stroke): circle layers coloured by level.
7. `checkpoint-eta-labels`: `eta_label` text beside the selected route's checkpoints, with overlap not allowed so the map thins them out. Add this layer only when the loaded style has a `glyphs` URL, and use a font the style lists (recorded in M0.4).
8. DOM markers: origin pin, destination pin, and one badge per route placed at the checkpoint nearest 35% (A), 50% (B), 65% (C) of that route's length. A badge shows the letter, duration, distance and the worst-level colour. Clicking it selects the route.

- Selecting a route changes layer filters only.
- Clicking a checkpoint opens a popup with: route letter and mile; ETA; wind and gust; rain; snow; level; and "Set by: wind" (or rain, snow, or several), with "(load rule L2)" or "(load rule L3)" added when `load_rule` is set. "Set by" lists the factors whose level equals the checkpoint's level.
- After a plan loads, fit the camera to all routes with padding: 420 px on the left on wide screens, 45% of the height at the bottom on narrow ones.
- The map container element carries live state for tests: `data-map-ready` (`true` once loaded), `data-route-count`, `data-selected-route`, `data-heatmap-points`, `data-heatmap-hour` (whole hour).

### 10.4 Heatmap rendering

- Source `heat`: one point feature per grid cell with a numeric property `w`.
- `heatmap-weight`: `["get", "w"]`.
- `heatmap-radius`: `["interpolate", ["exponential", 2], ["zoom"], 0, r0, 22, r0 × 4194304]` where `r0 = 2 × cell_size_m / 40075016.686 × 512`. This keeps the radius at two cell widths on the ground at every zoom.
- `heatmap-intensity`: `0.9`. With that radius, a uniform field of weight `w` draws at density `w`.
- `heatmap-color`: `["interpolate", ["linear"], ["heatmap-density"], …]` with stops 0 → `rgba(46,158,91,0)`; 0.06 → `rgba(46,158,91,0.35)`; 0.25 → `rgba(242,194,48,0.6)`; 0.5 → `rgba(242,140,40,0.7)`; 0.75 → `rgba(215,53,43,0.8)`; 1 → `rgba(123,45,142,0.85)`.
- `heatmap-opacity`: 0.75.
- `setHour(h)`: remember `h` and schedule one `requestAnimationFrame` if none is pending. The frame callback (`applyHour`) blends the two neighbouring hours linearly for a fractional `h`, writes `w` into the existing feature objects, and calls `source.setData`. So there is at most one update per frame.
- **Play:** advances the hour by 0.1 every 50 ms and stops at 48. The map gets the fractional hour; the slider thumb and label move on whole hours. Dragging the slider pauses playback.

### 10.5 Performance rules

- One `MapController` class owns the map. React components call its methods; map updates never go through React state.
- The slider's `input` handler calls `controller.setHour` directly. Only the label uses React state.
- Routes and checkpoints are GeoJSON layers, not DOM markers.
- Load `maplibre-gl` with a dynamic import so the form is usable before the map code arrives.
- On page load, call `/api/health` once to wake the API.
- Every fetch uses an `AbortController`; a newer request cancels the older one.

## 11. Folder structure

```
truck-routing/
├── AGENTS.md  ASSIGNMENT.md  CLAUDE.md  PLAN.md  PROGRESS.md  README.md
├── .gitignore  .env.example
├── scripts/deploy.sh
├── backend/
│   ├── manage.py  requirements.txt  requirements-dev.txt  .python-version
│   ├── pytest.ini  ruff.toml  .vercelignore
│   ├── config/            settings.py  urls.py  wsgi.py
│   ├── planner/
│   │   ├── urls.py  views.py  serializers.py  errors.py  exceptions.py  throttles.py
│   │   ├── domain/        constants.py  units.py  models.py  geo.py  risk.py
│   │   │                  checkpoints.py  scoring.py  recommend.py  corridor.py
│   │   ├── clients/       http.py  tomtom.py  photon.py  open_meteo.py
│   │   ├── services/      plan_trip.py  heatmap.py  geocode.py
│   │   └── tests/         conftest.py  fakes.py  test_*.py  fixtures/
│   └── scripts/           check_providers.py  check_live.py  dump_fixtures.py
├── frontend/
│   ├── package.json  vite.config.ts  vercel.json  .vercelignore  playwright.config.ts  index.html
│   ├── src/
│   │   ├── main.tsx  App.tsx  index.css
│   │   ├── api/           types.ts  client.ts
│   │   ├── hooks/         useTripPlan.ts  useHeatmap.ts  useLocationSuggest.ts  useDebouncedValue.ts
│   │   ├── components/    TripForm  LocationInput  RecommendationBanner  RouteList  RouteCard
│   │   │                  CheckpointTable  ForecastSlider  Legend  Notices  Attribution
│   │   ├── map/           MapView.tsx  MapController.ts  mapStyle.ts  routeLayers.ts
│   │   │                  checkpointLayers.ts  heatmapLayer.ts  heatmapFrames.ts  colors.ts
│   │   └── lib/           format.ts  time.ts  risk.ts
│   └── e2e/               *.spec.ts  fixtures/plan.json  fixtures/heatmap.json
├── relay/                 wrangler.jsonc  src/index.js
├── docs/                  WALKTHROUGH.md  screenshots/
└── .github/workflows/ci.yml
```

- Do not put a `pyproject.toml` in `backend/`; Vercel may read dependencies from it instead of `requirements.txt`.
- Do not add `django-cors-headers`; the frontend and API share an origin.
- `backend/.vercelignore` lists `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `planner/tests`, `scripts`. `frontend/.vercelignore` lists `node_modules`, `dist`, `e2e`, `test-results`, `playwright-report`. Without these the CLI uploads the virtual environment, because the repo's `.gitignore` is one folder up.

**Commands**

| Task | Command |
|---|---|
| Backend setup | `cd backend && uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt` |
| Backend run | `backend/.venv/bin/python backend/manage.py runserver 8000` |
| Backend tests and lint | `cd backend && .venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .` |
| Frontend setup and run | `cd frontend && npm install && npm run dev` |
| Frontend checks | `cd frontend && npm run lint && npm run typecheck && npm test && npm run build` |
| Browser tests, mocked API | `cd frontend && npm run e2e` |
| Browser tests, live site | `cd frontend && E2E_BASE_URL=https://<app-domain> npm run e2e:live` |
| Documentation screenshots | `cd frontend && E2E_BASE_URL=https://<app-domain> npm run e2e:docs` |
| Deploy | `./scripts/deploy.sh [relay|api|frontend|all]` (default `all`) |

npm scripts: `typecheck` = `tsc --noEmit` (or the template's `tsc -b`); `test` = `vitest run`; `e2e` = `playwright test --grep-invert "@live|@docs"`; `e2e:live` = `playwright test --grep @live`; `e2e:docs` = `playwright test --grep @docs`.

## 12. Milestones and steps

### M0 — Setup and provider checks

**M0.1 Repository hygiene**
- Files: `.gitignore`, `.env.example`, `README.md` (title only).
- Do:
  - Extend the existing `.gitignore` for Python, Node, `.vercel/`, `.wrangler/` and Playwright output. Keep its `.env` lines.
  - Write `.env.example` with every name in the "`.env`" rows of §9.5 and placeholder values.
  - Check which of `TOMTOM_API_KEY`, `VERCEL_TOKEN`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` are set in `.env`. Print names only. Record any missing one under "Needs the user".
  - Make the first commit.
- Verify: `git check-ignore -q .env` exits 0; `git ls-files` does not list `.env`; `git log --oneline` shows one commit.

**M0.2 Backend skeleton**
- Files: `backend/manage.py`, `config/{__init__,settings,urls,wsgi}.py`, `planner/{__init__,apps,urls,views}.py`, `requirements.txt`, `requirements-dev.txt`, `.python-version` (3.12), `pytest.ini`, `ruff.toml`, `planner/tests/{__init__,conftest,test_health}.py`.
- Do:
  - Runtime packages: Django 5.2 LTS, Django REST Framework, `requests`, `python-dotenv`. Dev packages: `pytest`, `pytest-django`, `responses`, `ruff`. Pin exact versions. `requirements-dev.txt` starts with `-r requirements.txt`.
  - Settings: load `.env` from the repo root with `python-dotenv` (it is absent in production, which is fine); `DEBUG` from `DJANGO_DEBUG`; `SECRET_KEY` as described in §9.5; `ROOT_URLCONF = "config.urls"`; `WSGI_APPLICATION = "config.wsgi.application"`; `DATABASES = {}`; `INSTALLED_APPS = ["rest_framework", "planner"]`; `MIDDLEWARE` = `GZipMiddleware`, `SecurityMiddleware`, `CommonMiddleware`; `LocMemCache`; `USE_TZ = True`; `APPEND_SLASH = False`; `ALLOWED_HOSTS = [".vercel.app", "localhost", "127.0.0.1"]`; console logging at INFO.
  - DRF settings: empty `DEFAULT_AUTHENTICATION_CLASSES` and `DEFAULT_PERMISSION_CLASSES`, `UNAUTHENTICATED_USER = None`, JSON renderer and JSON parser only.
  - `pytest.ini`: `DJANGO_SETTINGS_MODULE = config.settings`, `pythonpath = .`, `testpaths = planner/tests`.
  - `conftest.py`: a fixture used by every test that clears the Django cache before the test, so cached results and throttle counts do not leak between tests.
  - `GET /api/health` (§8).
- Verify: `pytest` passes; `ruff check` and `ruff format --check` are clean; `manage.py check` reports no issues; with the server running, `curl -s localhost:8000/api/health` returns the JSON.

**M0.3 Frontend skeleton**
- Files: `frontend/*` from `npm create vite@latest frontend -- --template react-ts`; Tailwind via `@tailwindcss/vite`; Vitest with jsdom and Testing Library; Vite dev proxy `/api` → `http://127.0.0.1:8000`; the npm scripts in §11.
- Do: `App` shows the title and the `status` from `/api/health`.
- Verify: `npm run lint`, `npm run typecheck`, `npm test` (one small test) and `npm run build` all pass; with both dev servers running, `curl -s localhost:5173/api/health` returns the JSON.

**M0.4 Live provider checks**
- Files: `backend/scripts/check_providers.py`.
- Do: a script that reads keys from the environment, runs each check below, times it, and prints one summary line per check. It never prints a key or a URL containing one. It exits non-zero if a check marked "must pass" fails.
  1. **TomTom, medium route (must pass).** Chicago (41.8756, −87.6244) → Denver (39.7392, −104.9849), parameters from §9.1, departure 2 hours from now, load 42,000 lb. Pass: HTTP 200 and at least 1 route with points and a travel time. Record: route count, point count of the first route, number of `progress` entries, seconds taken.
  2. **TomTom, long route.** New York (40.7128, −74.0060) → Los Angeles (34.0522, −118.2437), same parameters. Record: HTTP status, route count, seconds taken. Any outcome is handled by §9.1; nothing here blocks.
  3. **Photon.** `q=chica` with the parameters in §9.2. Record: status, the property names of the first feature, and whether a label containing "Chicago" is in the top 3.
  4. **TomTom geocode (must pass).** `Denver, CO`. Pass: a result with a position.
  5. **Open-Meteo (must pass).** POST with 3 points and the parameters in §9.3 for the next 6 hours, directly to `api.open-meteo.com`. Pass: a list of 3 objects, each with 7 hourly values per variable. Record: the `X-RateLimit-Cost` header (expected `3.0`).
  6. **Basemap.** GET the OpenFreeMap style URL in §10.3. Record: status, whether it has a `glyphs` URL, and the distinct `text-font` names it uses.
  7. **Relay** (only with `--relay`, used in M1.1).
- Verify: checks 1, 4 and 5 pass, or the failure matches a row in §9.6 and that fallback is noted. All recorded values are written in the M0 self-check in `PROGRESS.md`.

### M1 — Walking skeleton, live

**M1.1 Weather relay**
- Files: `relay/wrangler.jsonc`, `relay/src/index.js`, `scripts/deploy.sh` (the `relay` part), `backend/scripts/check_providers.py` (the `--relay` check).
- Do:
  - Implement §9.4.
  - If `.env` has no `WEATHER_RELAY_KEY`, generate one with `openssl rand -hex 24` and append it.
  - `deploy.sh relay`: from `relay/`, run `npx wrangler@latest deploy`, then pipe the key to `npx wrangler@latest secret put RELAY_KEY`. Wrangler reads `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` from the environment.
  - Take the Worker's `https://….workers.dev` URL from the deploy output and write it to `.env` as `RELAY_URL` (no trailing slash).
  - The `--relay` check reads `RELAY_URL` and `WEATHER_RELAY_KEY` and tests: `/health`; a forecast request with no key; a 2-point forecast request with the key.
- Verify: `/health` returns `ok`; the request without the key returns 403; the request with the key returns a list of 2 and an `x-ratelimit-remaining` header above 500. If that header is 500 or lower, the relay is not getting its own quota: stop and record it under "Blocked".

**M1.2 GitHub repository**
- Do: for each secret in `.env`, search `git log -p` for its first 8 characters and confirm there is no match. Then run `gh repo create weather-aware-truck-routing --public --source=. --remote=origin --push`.
- Verify: `gh repo view --json url,visibility` shows `PUBLIC`; `git ls-remote origin` lists `main`.

**M1.3 Deploy the API**
- Files: `scripts/deploy.sh` (the `api` part), `backend/.vercelignore`.
- Do:
  - If `.env` has no `PROD_DJANGO_SECRET_KEY`, generate one with `openssl rand -hex 32` and append it.
  - `deploy.sh api` runs these from the repo root with `VERCEL_TOKEN` in the environment:
    1. `npx vercel@latest project add truck-weather-routing-api` (ignore "already exists").
    2. `npx vercel@latest link --yes --project truck-weather-routing-api --cwd backend`.
    3. For each of `TOMTOM_API_KEY`, `DJANGO_SECRET_KEY` (value of `PROD_DJANGO_SECRET_KEY`), `OPEN_METEO_BASE_URL` (value of `RELAY_URL`), `WEATHER_RELAY_KEY`, `DJANGO_DEBUG` (`false`): remove the production variable if it exists (`npx vercel@latest env rm NAME production --yes --cwd backend`, ignoring errors), then pipe the value to `npx vercel@latest env add NAME production --cwd backend`.
    4. `npx vercel@latest deploy --prod --yes --cwd backend`. Its standard output is the deployment URL.
    5. `npx vercel@latest inspect <deployment URL> --cwd backend` and read the aliases. The API domain is the alias that starts with the project name and ends in `.vercel.app`.
  - The script must not echo secret values and must be safe to run again.
- Verify: `curl -s https://<api-domain>/api/health` returns the health JSON with status 200 and no login page. The domain is written in `PROGRESS.md`.

**M1.4 Deploy the frontend**
- Files: `frontend/vercel.json`, `frontend/.vercelignore`, `scripts/deploy.sh` (the `frontend` part).
- Do:
  - `frontend/vercel.json`: `{"rewrites": [{"source": "/api/:path*", "destination": "https://<api-domain>/api/:path*"}]}` with the real API domain from M1.3.
  - `deploy.sh frontend`: create and link project `truck-weather-routing` with `--cwd frontend`, then `npx vercel@latest deploy --prod --yes --cwd frontend`, then find the app domain as in M1.3.
- Verify: `curl -s https://<app-domain>/` returns the app's HTML; `curl -s https://<app-domain>/api/health` returns the health JSON; `./scripts/deploy.sh` with no argument runs all three parts a second time without error. Both URLs are in `PROGRESS.md` and `README.md`.

### M2 — Domain logic (write tests first)

All files are under `backend/planner/domain/`, with tests in `backend/planner/tests/`. Nothing in this package imports Django, `requests`, `clients` or `services`.

**M2.1 Constants, units, models, errors**
- Files: `constants.py`, `units.py`, `models.py`, `planner/errors.py`, `test_units.py`.
- Verify: tests for lb → kg (42,000 lb → 19,051 kg rounded), metres → miles (1,609.344 m → 1.0), level ordering (`LOW < MODERATE < … < NO_TRAVEL`), scores 0–4 and string values.

**M2.2 Geometry**
- Files: `geo.py`, `test_geo.py`.
- Do: haversine; cumulative distance; position at distance; Douglas–Peucker (iterative, not recursive, returning the kept indices); Web Mercator forward and inverse; bounding box.
- Verify: one degree of latitude is 69.1 miles ±0.2%; the position halfway along a two-point line is the midpoint; simplifying a 10,000-point noisy straight line keeps both ends and leaves no dropped point farther than the tolerance from the result; Mercator round trip within 1e-6 degrees.

**M2.3 Risk classification**
- Files: `risk.py`, `test_risk.py`.
- Verify: table-driven tests with these exact cases (load 0 unless stated; other factors at 0):

  | Factor | Value → expected level |
  |---|---|
  | Wind | 24.9 → low; 25 → moderate; 34.9 → moderate; 35 → high; 44.9 → high; 45 → severe; 54.9 → severe; 55 → no_travel |
  | Rain | 0.099 → low; 0.10 → moderate; 0.249 → moderate; 0.25 → high; 0.499 → high; 0.50 → severe; 1.00 → severe; 1.001 → no_travel |
  | Snow | 0.49 → low; 0.5 → moderate; 0.99 → moderate; 1.0 → high; 1.99 → high; 2.0 → severe; 3.0 → severe; 3.01 → no_travel |
  | L1 | wind 55, load 0 → no_travel, `load_rule` null |
  | L2 | wind 45 and 54.9 at load 30,000 → severe, null; at load 30,001 → no_travel, `"L2"` |
  | L3 | wind 35 and 44.9 at load 40,000 → high, null; at load 40,001 → severe, `"L3"` |
  | Rules not applying | wind 34.9 at load 80,000 → moderate, null; wind 44.9 at load 35,000 → high, null |
  | Gust | wind 10, gust 46 → severe; wind 30, gust 20 → moderate |
  | Worst factor | wind low + rain high + snow moderate → high; wind severe + rain low → severe; snow no_travel + others low → no_travel; all low → low |

**M2.4 Checkpoints and ETAs**
- Files: `checkpoints.py`, `test_checkpoints.py`.
- Verify:
  - Miles: (T=100, I=25) → 0, 25, 50, 75, 100. (60, 25) → 0, 25, 50, 60. (8, 10) → 0, 8. (50.2, 25) → 0, 25, 50.2.
  - Interval choice: 1,000 miles at 10 stays 10; 1,500 at 10 becomes 25; 3,500 at 25 becomes 50; 3,500 at 10 becomes 50; 6,500 at any interval raises `route_too_long`.
  - ETA: a 120-mile route with knots (0 mi, 0 h), (60 mi, 2 h), (120 mi, 3 h) gives 1 h at mile 30, 2 h at mile 60, 2.5 h at mile 90.
  - A route whose duration is over 96 hours raises `route_too_long`.
  - Hour rule: 14:00:00 stays 14:00; 14:00:01 and 14:59 become 15:00.

**M2.5 Segments and summaries**
- Files: `scoring.py`, `test_scoring.py`.
- Verify: levels low, high, low at miles 0, 25, 50 give high = 25 miles (from 12.5 to 37.5) and low = 25; miles by level sum to T; neighbouring equal levels merge into one segment; each segment's first and last coordinates are the positions at its start and end miles, and neighbouring segments share that point; average risk for the example is `2 × 25 / 50 = 1.0`; `worst_level` and the four maxima are correct.

**M2.6 Recommendation**
- Files: `recommend.py`, `test_recommend.py`.
- Verify, one test each:
  1. Fewer Severe miles beats a much shorter time. `decided_by` is `severe_miles`.
  2. Equal Severe miles: fewer High miles wins. `decided_by` is `high_miles`.
  3. Equal Severe and High: average risk 0.20 beats 0.30. `decided_by` is `average_risk`.
  4. Average risk 0.20 and 0.25 (difference exactly 0.05) count as tied: the shorter time wins. `decided_by` is `duration`.
  5. Everything equal: route A wins. `decided_by` is `provider_order`.
  6. A route with No Travel miles never beats one without, even if it is faster and has fewer Severe miles.
  7. Every route has No Travel miles: status `no_travel`, the route with the fewest is named, and the headline is the `no_travel` text.
  8. Status `caution` when the winner has High or Severe miles, `ok` when it has neither; headlines match §6.7 exactly.
  9. Ranks are 1..n with no repeats; `recommended` is true only on rank 1; with one route `decided_by` is `only_route`; two routes work.
  10. `reasons` stops at the deciding criterion, omits the No Travel line when all are 0, and formats values as in §6.7.

**M2.7 Heatmap severity and corridor grid**
- Files: `risk.py` (severity functions), `corridor.py`, `test_severity.py`, `test_corridor.py`.
- Verify:
  - Severity at every anchor in §6.8 (for example wind 25 → 0.25, wind 30 → 0.38, rain 0.25 → 0.5, snow 3.0 → 1.0, wind 70 → 1.0).
  - Severity never decreases as any one input rises (check on a grid of values).
  - Load rules: wind 40 at load 40,001 → 0.88 (score 2.5 + 1); wind 50 at load 30,001 → 1.0.
  - For 200 seeded random inputs that are at least 0.01 away from every threshold, the floor of the unrounded 0–4 score equals the score from §6.3.
  - Nulls follow §6.8.
  - Corridor: a straight 300-mile route gives at most 150 cells; every route point is within one cell width of a cell centre; the same input gives the same output order; a 2,500-mile route gives a larger `cell_size_m` than a 300-mile one; three 3,000-point routes finish in under 0.5 s.

### M3 — Provider clients

Tests use `responses` to mock HTTP. No test calls a real provider. Fixtures are hand-made (D25) in the shapes shown in §9.

**M3.1 TomTom routing**
- Files: `clients/http.py`, `clients/tomtom.py`, `test_tomtom.py`, `tests/fixtures/tomtom_*.json`.
- Do: §9.1 in full, plus the route cache (§7).
- Verify:
  - The request URL and parameters match §9.1 exactly: truck mode, both `extendedRouteRepresentation` values, weight in kg, `departAt` with `+00:00`; and `departAt` is absent when the departure is 2 minutes away.
  - A 3-route response parses into three `RawRoute`s with normalised knots (first (0, 0), last (length, duration)).
  - Sparse `progress`, `progress` without `distanceInMeters`, and missing `progress` all produce valid knots.
  - A 1-route response triggers the fallback requests in the stated order and stops as soon as there are 3.
  - A duplicate candidate is rejected; a failing candidate is skipped.
  - `NO_ROUTE_FOUND` → `no_route_found`; 429 → `routing_rate_limited`; 403 → `routing_unavailable`; a timeout retries once without alternatives; two timeouts → `upstream_timeout`.
  - The key does not appear in any exception message or captured log record.
  - A repeated identical call makes no HTTP request.

**M3.2 Suggestions**
- Files: `clients/photon.py`, `clients/tomtom.py` (geocode function), `services/geocode.py`, `test_geocode.py`.
- Verify: Photon results become label, lat, lon with the label rule in §9.2 (including a feature with no `name`); each row of the "which provider answers" table; a repeated query makes no second HTTP call; an error result is not cached.

**M3.3 Open-Meteo**
- Files: `clients/open_meteo.py`, `test_open_meteo.py`.
- Verify:
  - The POST body matches §9.3, including the two window hours.
  - 650 points make 3 calls, one after another.
  - A single-object response is handled.
  - Rain is `rain + showers`; nulls follow §6.5.
  - Cached points are not requested again; a partly cached set requests only the missing points.
  - `Retry-After: 2` retries once; `Retry-After: 40` raises `weather_rate_limited` with 40.
  - With a relay base URL: the key header is sent to the relay; a relay 503 is retried against `api.open-meteo.com` without the header.
  - With the default base URL: no key header is sent.
  - A 400 on POST falls back to GET requests of at most 100 points.
  - A timeout raises `upstream_timeout`.

### M4 — API

**M4.1 Plan service**
- Files: `services/plan_trip.py`, `tests/fakes.py`, `test_plan_trip.py`.
- Do: the plan flow in §5. `fakes.py` holds a fake route source (straight-line routes with known lengths and durations) and a fake weather source whose values depend on position and hour in a simple, documented way, so tests can work out expected results by hand.
- Verify:
  - With three fake routes and fake weather that puts a severe band on route B only, the response matches numbers worked out in the test: checkpoint count, levels, miles by level, average risk, ranks, `decided_by`, headline.
  - Each checkpoint used the hour given by §6.5 (the fake weather encodes the hour in its values).
  - A 1,500-mile route requested at 10 miles reports `interval_mi: 25`, `adjusted: true` and the reason text.
  - Two fake routes produce the "Only 2 distinct route(s)…" warning.
  - A weather error or routing error is raised unchanged; no partial plan is returned.
  - The heatmap block has 1–150 points and `start` equal to the departure floored to the hour.

**M4.2 Endpoints, validation, errors, throttling**
- Files: `planner/{serializers,views,urls,exceptions,throttles}.py`, `test_api.py`.
- Verify (DRF test client, services patched with fakes):
  - `/api/plan` returns every key shown in §8 with the stated rounding.
  - Each invalid input returns 400 with the field named in `details`: missing origin; latitude 91; empty label; interval 15; load −1; load 80,001; load 1.5; departure 11 days ahead; departure 2 hours ago; departure without an offset.
  - Origin and destination 0.5 miles apart return `same_location`.
  - A departure 10 minutes ago is accepted, `trip.depart_at` equals the fixed "now", and the warning is present.
  - Every error code in §8 has a test checking status, `code` and `message`.
  - `/api/geocode/suggest` with 2 characters returns 400.
  - With the `plan` rate overridden to 2/min, the third request returns 429 `rate_limited` with `retry_after_s` set.
  - An unknown path returns the error format with `not_found`.

**M4.3 Heatmap service and endpoint**
- Files: `services/heatmap.py`, `test_heatmap.py`.
- Verify: 49 timestamps one hour apart starting at `start`; one row of 49 values per point, all from 0 to 1; with the same weather, load 45,000 gives a higher value than load 0 for wind 40; 151 points, `hours: 24`, and a `start` not on the hour each return 400; a second identical call makes no HTTP request.

**M4.4 Fixtures for the browser tests, and the live check**
- Files: `backend/scripts/dump_fixtures.py`, `backend/scripts/check_live.py`, `planner/tests/test_fixture_contract.py`, `frontend/e2e/fixtures/{plan,heatmap}.json`.
- Do:
  - `dump_fixtures.py` runs the plan and heatmap services with the fakes from `fakes.py` and a fixed "now", and writes the two JSON files. The fake weather is chosen so the plan has three routes, at least one Severe stretch, and a recommended route that is not A.
  - `test_fixture_contract.py` regenerates both in memory and fails if they differ from the committed files.
  - `check_live.py <base URL>` uses real providers: plan Chicago → Denver at 25 miles and request its heatmap; plan New York → Los Angeles at 10 miles. It prints the `Server-Timing` values if present, total seconds, the compressed size of each plan response, and one checkpoint's raw values with its level.
- Verify:
  - The contract test passes.
  - `check_live.py http://127.0.0.1:8000` exits 0: each plan has 3 routes or the warning; every checkpoint has weather and a level; a recommendation exists; the long trip reports `adjusted: true`; the heatmap has 49 values per point.
  - The printed checkpoint's level matches §6.3 when checked by hand.
  - Target: the long trip finishes within 30 s.
  - Then run `./scripts/deploy.sh api` and `check_live.py https://<app-domain>`; it exits 0.

### M5 — Frontend: form, map, routes

**M5.1 API client, types, formatters**
- Files: `src/api/{types,client}.ts`, `src/lib/{format,time,risk}.ts` and their tests.
- Do: TypeScript types that mirror §8 exactly. `lib/risk.ts` holds only level names and colours, no thresholds.
- Verify: an error response becomes a typed `ApiError` with `code`, `message` and `retryAfterS`; a failed fetch becomes the "Could not reach the server…" error; requests can be aborted; 43,500 s formats as "12 h 05 min"; 1003.4 formats as "1,003 mi"; the ETA label and slider label format a fixed time correctly; a `datetime-local` string converts to ISO-8601 with an offset. `e2e/fixtures/plan.json` type-checks against the `TripPlan` type (import it in a test).

**M5.2 Trip form and location input**
- Files: `components/{TripForm,LocationInput}.tsx`, `hooks/{useDebouncedValue,useLocationSuggest}.ts` and their tests.
- Verify (Testing Library, mocked fetch): typing 3 or more characters makes exactly one request after the pause; 2 characters make none; arrow keys and Enter select a suggestion; missing fields, load 90,000 and a past date show messages and block submit; submit emits a request matching §8 with an offset time; typed-but-unpicked text resolves to the first suggestion, or shows "Choose a place from the list" when there is none.

**M5.3 Map base and browser-test setup**
- Files: `map/{MapView.tsx,MapController.ts,mapStyle.ts}`, `playwright.config.ts`, `e2e/map.spec.ts`.
- Do:
  - Install Playwright and run `npx playwright install chromium`.
  - `playwright.config.ts`: when `E2E_BASE_URL` is not set, start `npm run dev -- --port 5174 --strictPort` with `VITE_E2E=1` and use `http://127.0.0.1:5174`; when it is set, use that URL and start nothing. Mocked tests intercept `**/api/**` with `page.route`.
  - `MapView` creates the map once. Style: `VITE_MAP_STYLE_URL`, else OpenFreeMap; on a style load error, the raster fallback; when `VITE_E2E=1`, a blank local style (one background layer, no network).
  - Zoom controls and MapLibre's attribution control.
  - `MapController` methods: `showPlan(plan)`, `selectRoute(id)`, `openCheckpoint(routeId, index)`, `setHeatmap(grid, severity)`, `setHour(h)`, `setHeatmapVisible(on)`, `clear()`, and `debugState()` returning the layer ids in order, the selected route, the heatmap hour and the current heatmap weights.
  - The container's `data-*` attributes from §10.3.
  - When `VITE_E2E=1`, expose the controller as `window.__truckMap`.
- Verify (Playwright): the page loads; the map canvas is visible; `data-map-ready` becomes `true`; the browser console has no errors.

**M5.4 Routes and checkpoints on the map**
- Files: `map/{routeLayers,checkpointLayers,colors}.ts`, `e2e/routes.spec.ts`.
- Do: §10.3 items 3–8 and the popup.
- Verify (Playwright with the plan fixture, through `window.__truckMap`): layers 3–6 exist in the stated order; the `routes` source has one feature per segment and `checkpoints` one per checkpoint; `selectRoute("B")` changes the filters and `data-selected-route`; `openCheckpoint` shows a popup containing the mile, ETA, wind, gust, rain, snow, level and "Set by"; the camera centre is inside the union of the routes' bounding boxes; there is one route badge per route and clicking one selects that route.

**M5.5 Results panel and app state**
- Files: the remaining components in §10.2, `hooks/useTripPlan.ts`, `App.tsx`, component tests, `e2e/plan.spec.ts`.
- Do: component tests replace `MapView` with a stub (MapLibre does not run in jsdom).
- Verify:
  - Component tests: the "Recommended" tag is on the rank-1 card; miles by level show as numbers; each of the three banner styles renders its headline; the sampling notice and warnings render; the continuous-driving notice is always present.
  - Playwright with a mocked API: submit shows a loading state, then one card per route; the recommended route is selected first; clicking card B sets `data-selected-route` to B and fills the table with B's checkpoints; clicking a table row opens that checkpoint's popup; a 502 shows its message and a Retry button; a 503 with `retry_after_s: 2` shows a countdown and then retries by itself.
  - Inspect a screenshot of the results at 1440×900.

**M5.6 Redeploy and check live**
- Files: `e2e/live.spec.ts` (tagged `@live`).
- Do: `./scripts/deploy.sh`. The live test uses real providers and only the DOM: fill the form for Chicago → Denver, submit, wait for results.
- Verify: `npm run e2e:live` passes: at least one route card and one route badge appear, `data-route-count` matches the number of cards, the checkpoint table has rows, and no error message is shown. Inspect a screenshot from the live test: the routes are coloured by level, and ETA labels appear beside the selected route's checkpoints (the mocked tests cannot show these because their blank basemap has no fonts).

### M6 — Heatmap and forecast slider

**M6.1 Heatmap data and frames**
- Files: `hooks/useHeatmap.ts`, `map/heatmapFrames.ts` and their tests.
- Verify: the frame at hour 12.5 is the mean of hours 12 and 13 for every point; hours below 0 and above 48 clamp; a 24,000 m cell gives `r0` ≈ 0.613; a response for an older plan is ignored; a failed request sets the error state without touching the plan state.

**M6.2 Heatmap layer**
- Files: `map/heatmapLayer.ts`, `e2e/heatmap.spec.ts`.
- Do: §10.4.
- Verify (Playwright with both fixtures): in `debugState()` the `heatmap` layer comes before every `routes-*` layer; the `heat` source has one feature per point and `data-heatmap-points` matches; after `setHour(10)` and one animation frame the weights equal hour 10 of the fixture; `setHeatmapVisible(false)` hides the layer and `true` shows it.

**M6.3 Forecast slider**
- Files: `components/ForecastSlider.tsx` and its tests.
- Verify:
  - Component test: arrow keys change the value and the label; the slider is disabled before the heatmap loads; the failure state shows Retry.
  - Playwright: setting the slider to 20 sets `data-heatmap-hour` to 20 and changes the weights; play reaches 48 and stops; pause holds the hour; dragging while playing pauses.
  - Performance: call `setHour` for 0 to 48 in 0.25-hour steps, one per animation frame. The mean duration of `applyHour` is under 4 ms and no long task over 50 ms is reported by a `PerformanceObserver`. If the browser is using software GL, the limits are 12 ms and 150 ms; record which applied.
  - Inspect screenshots at hours 0 and 24.

**M6.4 Truck position marker (optional; skip it if any earlier step in M5 or M6 needed a fallback or rework)**
- Files: `map/MapController.ts`, `lib/time.ts`.
- Do: a marker on the selected route at the truck's position for the slider's hour, found by interpolating between the two checkpoints whose ETAs surround that time. Hidden once the hour is past the route's arrival.
- Verify: a unit test for position at a given time; in Playwright the marker's position changes when the slider moves.

**M6.5 Redeploy and check live**
- Do: `./scripts/deploy.sh`; extend `e2e/live.spec.ts`.
- Verify: `npm run e2e:live` passes: after a real plan the slider becomes enabled, `data-heatmap-points` is above 0, and moving the slider to 12 sets `data-heatmap-hour` to 12 and changes the label.

### M7 — Hardening

**M7.1 Edge cases and small screens**
- Do: the narrow-screen sheet in §10.1; labels and keyboard access for every control; visible focus styles; the states for fewer than 3 routes and for `no_travel`.
- Verify (Playwright with a mocked API at 390×844 and 1440×900): the page has no horizontal scroll; the form, route cards and slider can each be scrolled into view and used; the sheet collapses and opens; a mocked response for each error code in §8 shows that code's message; a mocked 2-route plan shows 2 cards and the warning. Inspect a screenshot at each size.

**M7.2 Performance pass**
- Do: add a `Server-Timing` response header to `/api/plan` with `routes`, `weather` and `compute` durations in milliseconds; confirm `maplibre-gl` builds into its own chunk.
- Verify: a unit test runs the plan service on three fake 3,000-mile routes of 40,000 points each and `compute` (everything except the fakes) takes under 1.5 s; `npm run build` lists a separate chunk containing MapLibre; `check_live.py` against the live URL prints the long trip's compressed response size. Target: under 400 KB. Numbers are recorded in `PROGRESS.md`.

**M7.3 Continuous integration**
- Files: `.github/workflows/ci.yml`.
- Do: on push and pull request. Job 1: Python 3.12, install `requirements-dev.txt`, `ruff check`, `ruff format --check`, `pytest`. Job 2: Node 22, `npm ci`, lint, typecheck, unit tests, build, `npx playwright install --with-deps chromium`, `npm run e2e`. No secrets are needed.
- Verify: push, then `gh run watch --exit-status $(gh run list --limit 1 --json databaseId -q '.[0].databaseId')` succeeds.

**M7.4 Code quality sweep**
- Do: remove dead code and stray debug output; a short docstring on each public domain function saying which rule in the brief it implements; consistent names; no thresholds outside `constants.py` and `risk.py`.
- Verify: every check in §11 passes; `git grep -nE "TODO|FIXME|console\.log"` finds nothing outside `backend/scripts/`; `git grep -nE "30000|40000|30_000|40_000" -- frontend/src` finds nothing, and `frontend/src/lib/risk.ts` holds only level names and colours.

### M8 — Final deployment and live verification

**M8.1 Deploy and verify**
- Do, in this order:
  1. Before deploying, time one request to `https://<app-domain>/api/health`. The site has been idle since M6.5, so this is the wake-up time. Record it.
  2. `./scripts/deploy.sh`.
  3. `check_live.py https://<app-domain>`.
  4. `npm run e2e:live`.
- Verify: steps 3 and 4 pass. Target: the wake-up request takes under 10 s.

**M8.2 Repository state**
- Verify: `git status` is clean and everything is pushed; the latest CI run is green; `gh repo view --json visibility` shows `PUBLIC`; the secret search from M1.2 still finds nothing; `README.md` shows the live URL.

### M9 — Documentation and walkthrough

**M9.1 README**
- Files: `README.md`.
- Do, in this order: what the app does; the live URL; one screenshot; an architecture diagram; how risk works (the tables in §6.3) and how the recommendation works (§6.7); assumptions and limits (decisions D2, D3, D7, D9–D15, D19, D20, D23 in plain words); API reference (§8); local setup; environment variables (§9.5); how to run the tests; how to deploy; attributions (TomTom; Open-Meteo, CC BY 4.0, with a link; OpenFreeMap, OpenMapTiles and OpenStreetMap; Photon).
- Verify: clone the repository into a temporary folder, follow the README's setup and test commands exactly, and confirm the backend tests, frontend checks and mocked browser tests pass there.

**M9.2 Walkthrough**
- Files: `docs/WALKTHROUGH.md`, `docs/screenshots/*`, `frontend/e2e/screenshots.spec.ts` (tagged `@docs`).
- Do:
  - The screenshot test runs against the live site and saves: the empty form; results for a real trip; an open checkpoint popup (opened by clicking a table row); the heatmap at hours 0 and 24; the narrow-screen layout.
  - `WALKTHROUGH.md` has three parts: a guided tour using those screenshots; a code tour naming the file that implements each rule (§6.3–§6.7); and a 3-minute demo script for a recorded video.
- Verify: every image path in the document exists; open each screenshot and confirm it shows what its caption says.

**M9.3 Final audit**
- Do: for every row of §13, write the evidence in `PROGRESS.md`: the test name, screenshot file or URL. List any gap plainly. Add "record the walkthrough video (optional)" to "Needs the user".
- Verify: every row has evidence, or its gap is listed. Make the final commit and push.

## 13. Requirement map

Every line of `ASSIGNMENT.md` appears here. "Test file" names are under `backend/planner/tests/` or `frontend/`.

| ID | Requirement in `ASSIGNMENT.md` | Steps | How it is verified |
|---|---|---|---|
| R1 | React + Django web app | M0.2, M0.3 | Both skeletons run; builds pass |
| R2 | User enters origin and destination | M3.2, M4.2, M5.2 | `test_geocode.py`; form tests |
| R3 | User enters departure date/time | M4.2, M5.2 | Validation tests in `test_api.py`; form emits an offset time |
| R4 | User enters load weight | M4.2, M5.2 | Validation tests; load reaches the risk rules (`test_plan_trip.py`) |
| R5 | 3 route options from a routing API | M3.1, M4.1, M4.4 | `test_tomtom.py`; `check_live.py` returns 3 or the warning |
| R6 | Sample weather every 10 / 25 / 50 miles | M2.4, M4.1, M5.2 | Checkpoint mile tests; selector in the form; adjusted-sampling notice (D7) |
| R7 | Use the estimated arrival time at each checkpoint | M2.4, M3.3, M4.1 | ETA tests; hour-selection test in `test_plan_trip.py` |
| R8 | Risk from the risk and load rules | M2.3, M4.1 | `test_risk.py` (rows K and L below); applied to every checkpoint in `test_plan_trip.py` |
| R9 | Recommend the best route, balancing risk and time | M2.6, M5.5 | `test_recommend.py`; banner tests |
| R10 | Show all routes on a map | M5.4, M5.6 | `e2e/routes.spec.ts`; live test |
| R11 | Show checkpoints | M5.4 | Checkpoint layers and feature count |
| R12 | Show risk levels | M5.4, M5.5 | Segment and checkpoint colours; legend; cards |
| R13 | Show ETAs | M5.4, M5.5 | Popup, ETA labels, checkpoint table |
| R14 | Show route summaries | M5.4, M5.5 | Route badges on the map; route cards |
| R15 | Weather heatmap along the trip corridor | M2.7, M4.3, M6.1, M6.2 | `test_corridor.py`; `test_heatmap.py`; `e2e/heatmap.spec.ts` |
| R16 | 0–48 hour forecast slider | M6.3, M6.5 | Slider tests; 49 time steps; live test |
| R17 | Third-party APIs for routing, geocoding, weather | M0.4, M3 | `check_providers.py` |
| K1 | Wind thresholds, all five levels | M2.3 | Wind row of the M2.3 table |
| K2 | Rain thresholds, all five levels | M2.3 | Rain row |
| K3 | Snow thresholds, all five levels | M2.3 | Snow row |
| L1 | ≥55 mph → No Travel for any load | M2.3 | L1 row |
| L2 | 45–54 mph + >30,000 lb → No Travel | M2.3 | L2 row (30,000 and 30,001) |
| L3 | 35–44 mph + >40,000 lb → Severe | M2.3 | L3 row (40,000 and 40,001) |
| P1 | Prefer fewest Severe miles | M2.5, M2.6 | `test_recommend.py` test 1 |
| P2 | Then fewest High miles | M2.6 | Test 2 |
| P3 | Then lowest average risk | M2.5, M2.6 | Test 3 |
| P4 | Then shortest travel time | M2.6 | Tests 4 and 5 |
| DEL1 | GitHub repository | M1.2, M8.2 | Public repo; CI green; no secrets |
| DEL2 | Hosted application | M1.3, M1.4, M8.1 | `check_live.py` and `e2e:live` pass on the public URL |
| E1 | 40%: routes, weather, risk, recommendation | M2, M3, M4 | Unit tests and the live check |
| E2 | 40%: UI, map and heatmap smoothness and performance | M5, M6, M7.1, M7.2 | Browser tests; M6.3 timing limits; screenshot inspection |
| E3 | 15%: code quality | M7.3, M7.4, layering in §5 | Lint, types, CI, sweep |
| E4 | 5%: documentation and walkthrough | M9 | Fresh-clone test; walkthrough |
| G1 | Correctness and clarity over extra features | §14 | Only M6.4 is optional; nothing else is extra |

## 14. How the evaluation weights shape priorities

- **Logic (40%)** is built first and tested hardest. M2 is test-first with a test on every threshold. The app shows the raw wind, gust, rain and snow values beside each level, so a reviewer can check any classification against the brief's table by eye.
- **UI, map and heatmap (40%)** gets three milestones (M5, M6, M7). The specific measures are: map updates outside React, GeoJSON layers, one heatmap update per frame, small responses, a fast-waking host, measured limits for slider speed, and screenshot inspection.
- **Code quality (15%)** comes from the structure: pure domain functions, thin views, typed models on both sides, one constants file, lint and CI. M7.4 is a dedicated sweep.
- **Documentation (5%)** is written last, in M9, from notes kept in `PROGRESS.md`.

If time runs short, cut in this order and never ship a step whose check fails: M6.4; then the play button in M6.3; then M7.3; then the ETA text labels on the map. Do not cut anything in M2, M3 or M4.

## 15. Risks and edge cases

| Risk or case | What to do |
|---|---|
| TomTom returns fewer than 3 routes | Fallback requests in §9.1; then a warning in the UI |
| Long routes time out at TomTom | Retry without alternatives, then fallback requests |
| A fallback route request fails | Skip that candidate; the plan continues |
| Open-Meteo minute limit hit | `weather_rate_limited` with seconds; the UI counts down and retries once |
| Relay is down or blocked | Direct call to Open-Meteo once |
| Relay does not get its own quota | M1.1 checks `x-ratelimit-remaining`; if 500 or lower, stop and record under "Blocked" |
| Weather fails after routes were found | The whole plan fails with the weather error (D26) |
| Heatmap request fails | Routes stay on screen; the slider shows "Heatmap unavailable" with Retry |
| Departure in the past or beyond 10 days | Rules in §8; up to 60 minutes late is planned from now with a warning |
| Trip longer than 96 hours or 6,000 miles | `route_too_long` |
| No road route (islands, overseas) | `no_route_found` |
| Same origin and destination | `same_location` |
| Route shorter than the interval | Two checkpoints: origin and destination |
| Missing forecast values | Rules in §6.5 and §6.8 |
| Daylight-saving changes | All maths in UTC; only display uses local time |
| Calm weather leaves the heatmap faint | Expected; the legend explains the ramp |
| Vercel instance cache is not shared | Caches are only an optimisation |
| All visitors share one throttle bucket | Limits in §8 are sized for the whole app |
| Large route geometry | Simplify to 3,000 points; check response size in M7.2 |
| The CLI uploads `.venv` to Vercel | `.vercelignore` files (§11) |
| A secret is committed | `.gitignore` first; history search in M1.2 and M8.2 |
| Double submit or a stale response | Abort the older request; ignore responses for older plans |
| Public API abused to burn quotas | Throttle; relay key |
| Colour-blind users | Level names always shown with colours |
| OpenFreeMap outage | Raster fallback |
| Basemap without fonts | ETA labels layer is skipped (§10.3) |
| Routes crossing the 180° meridian | Out of scope (North America); stated in README |

## 16. Open items for the user

These could not be confirmed from primary sources on 2026-12-07. None blocks the build.

1. **TomTom terms.** The terms page did not load. It is unconfirmed whether TomTom allows its routes to be drawn on a non-TomTom basemap and how long results may be cached. The plan caches routes for 10 minutes in memory and stores no TomTom data in the repo. If TomTom requires its own map, change `VITE_MAP_STYLE_URL` to a TomTom style (200,000 free tile requests a month) and add a domain-restricted key.
2. **Three alternatives on very long truck routes.** TomTom documents no distance cap, but it is untested. M0.4 tests New York → Los Angeles.
3. **Vercel Hobby and Open-Meteo free tier are for non-commercial use.** Fine for an assignment; both would need paid plans for a commercial product.
4. **Walkthrough video.** The plan produces a written walkthrough and a script. Recording a video, if wanted, is up to the user.
