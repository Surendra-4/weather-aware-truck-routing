# Weather-Aware Truck Routing

A web app that helps a truck driver choose the safest route. The driver enters an origin, a destination, a departure time and a load weight. The app gets three truck routes, reads the forecast along each one at the time the truck would be there, rates every stretch Low, Moderate, High, Severe or No Travel, and recommends a route. Everything is shown on a map, with a forecast heatmap of the corridor that can be moved through the next 48 hours.

## Live application

**https://truck-weather-routing-two.vercel.app**

Enter two places in North America, for example Chicago and Denver, and press "Plan trip". TomTom needs 3 to 5 seconds to find three truck routes, and that is most of the work. The page asks for them as soon as both places are chosen, so the plan usually arrives about a second after the button is pressed, and in 3 to 6 seconds when it is pressed at once.

![Three truck routes from Chicago to Denver coloured by risk level, with the forecast heatmap underneath](docs/screenshots/02-results.png)

- **The map** shows the land in its natural colours, softly: green plains, tan high country, mountain relief, blue water.
- **Routes** are coloured by risk level along their length. The selected route is drawn wider, with its checkpoints and their ETAs. Click a route, its badge or its strip to select it.
- **Route strips** in the panel put the three routes on one mile scale, in travel order, so you can see where each route's bad stretch falls. Move the pointer along the selected strip to read a checkpoint; click to open it on the map.
- **Checkpoints** show their raw wind, gust, rain and snow values beside the level they produce. Click one on the map or in the table. If a load rule raised the level, it says which.
- **The forecast slider** moves the heatmap from the departure hour to 48 hours later. "Play forecast" animates it.
- **Place search** answers as you type. Cities come from a list the page holds, largest first, from the second letter: "chi" shows Chicago at once. Addresses and small towns are searched on the server after a short pause.
- **While a plan is made** the page shows what is really happening: the step in hand and the seconds that have passed, the two places pinned on the map, then the routes as empty outlines as soon as they are found, then their weather colours.
- **On a phone** the panel becomes a sheet under the map that folds away.

[`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) has a guided tour with screenshots and a tour of the code.

## Design

The interface is built for a driver planning a trip before setting off, on a phone or a laptop.

- **A route is a line, so it is drawn as one.** The three routes are straightened onto one mile scale, in travel order. The strips show where a bad stretch falls, not only how long it is.
- **Colour means risk.** The five level colours are the only colours in the interface that mean anything, and each always stands beside its name. Buttons, selection, focus and errors are drawn in ink: by inversion, or by a heavier line.
- **Two grounds in the panel.** The trip is asked for on a dark block and the answer is read on a warm cream, like the margin of a printed map. What floats over the map stays white.
- **The map is the earth.** The land is drawn in its natural colours, and every route is a coloured line inside a black outline so it stands clear of the country it crosses.
- **One typeface**, Encode Sans, served by the site: condensed for labels and figures, expanded for the product name and the route letter.
- **Square corners and ruled lines.** A 4px line opens a section, a 1.5px line bounds a control, a 1px line separates rows. There are no shadows.
- **Nothing moves unless the data changed**, and all motion stops when the system asks for reduced motion.

## Architecture

```text
Browser: React + TypeScript, MapLibre GL JS
   │  same-origin /api/*  (Vite proxy in development, Vercel rewrite in production)
   ▼
Django REST API (stateless, no database)
   ├─ views, serializers     HTTP, validation, the error format
   ├─ services               one plan = routes + weather + recommendation
   ├─ domain                 pure functions: risk, checkpoints, scoring, recommendation, grid
   └─ clients                TomTom, Photon, Open-Meteo
          │                │                  │
          ▼                ▼                  ▼
       TomTom           Photon        Cloudflare Worker relay ──► Open-Meteo
  (truck routes,   (place search,        (hourly forecast)
   place search)      backup)
```

- **Two requests per trip.** `POST /api/plan` returns the routes, checkpoints, risk and recommendation. `POST /api/heatmap` then returns the heatmap, so the routes are on screen sooner.
- **Place search is two layers.** The page holds a list of the 4,574 cities of 15,000 people or more in the United States, Canada and Mexico, and searches it in the browser with each keystroke. Only when that list does not fill the six suggestions does it ask the server, which asks TomTom's search-as-you-type and falls back to Photon.
- **The wait is shortened and shown.** Once both places are chosen the page calls `POST /api/plan/prepare`, which puts the trip's routes in the server's cache. The plan is then sent as a stream of two lines, the routes first, so the page can draw them while their weather is being read.
- **All risk and recommendation logic is in `backend/planner/domain/`**, as pure functions with no Django or HTTP imports. The frontend holds no thresholds; it shows what the API returns.
- **The map is driven by one object**, `frontend/src/map/MapController.ts`. React hands it data; moving the slider never re-renders the page.
- **The weather relay** exists because Open-Meteo's free limit is shared by everything on a host's IP address. A Cloudflare Worker gets a limit of its own.

## Risk rules

Each checkpoint is classified with the assignment's thresholds:

| Condition    | Low    | Moderate  | High      | Severe    | No Travel |
| ------------ | ------ | --------- | --------- | --------- | --------- |
| Wind (mph)   | < 25   | 25–34     | 35–44     | 45–54     | ≥ 55      |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00    |
| Snow (in/hr) | < 0.5  | 0.5–1.0   | 1.0–2.0   | 2.0–3.0   | > 3.0     |

Load rules, applied to the wind level:

- 55 mph or more is No Travel for any load.
- 45–54 mph with more than 30,000 lb is No Travel.
- 35–44 mph with more than 40,000 lb is Severe.

How the table is read where it leaves room:

- A value on a boundary belongs to the higher level (0.25 in/hr of rain is High), except at the top of rain and snow, which the assignment writes as "greater than" (1.00 in/hr is Severe).
- Wind is the higher of sustained wind and gust.
- Rain is rain plus showers. Snow is snowfall depth, not water equivalent.
- "Load weight" is the cargo. The routing service is sent cargo plus a 35,000 lb empty truck, capped at 80,000 lb.
- A checkpoint's level is the worst of its wind, rain and snow levels.

Weather is read at each checkpoint's own coordinates for the forecast hour that contains the truck's estimated arrival there. ETAs assume continuous driving with no rest breaks.

## Recommendation

Each checkpoint stands for the road halfway to its neighbours, so every route gets miles at each level that add up to its length. The routes are then compared in the assignment's order:

1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk (the level score 0 to 4, weighted by miles)
4. Shortest travel time

Two things are added around that list, and the app says so in the reasons it shows:

- **No Travel miles are compared first.** The assignment does not rank them, but a route that cannot be driven must never beat one that can.
- **Average risk within 0.05 of the best counts as a tie**, so travel time decides between routes whose risk is practically the same.

If every route has No Travel miles, the app says travel is not advised and names the least exposed route.

## Assumptions and limits

- Forecasts come from Open-Meteo and reach 16 days ahead. A departure can be up to 10 days ahead and a trip up to 96 hours long.
- One plan may sample 360 intervals across its routes. If the chosen interval needs more, the next one is used and the app says so. Three routes of about 1,200 miles fit at 10 miles; coast to coast is sampled every 25.
- The heatmap grid has at most 150 cells, so a long trip gets large cells (about 100 km for Chicago to Denver). More cells would use up the free weather quota about twice as fast. The heatmap shows a continuous 0–1 severity built from the same thresholds, so ordinary weather is visible too. Hour 0 is the departure time rounded down to the hour.
- Place search is limited to North America, and all units are miles, mph, lb and inches.
- A search on the server costs one TomTom request, from the same 2,500 a day that routing uses. Typing a city of 15,000 people or more costs none. An answer is kept by the hosting provider's cache for a day, so a text many people type is searched once.
- The city list is as of the day it was built from GeoNames. `python3 -I scripts/build_cities.py <cities15000.zip> <admin1CodesASCII.txt>` builds it again from fresh downloads.
- Routes that cross the 180° meridian are not handled.
- Caches are in memory and are lost when a serverless instance restarts. They only save time. Finding routes ahead of the plan relies on the route cache, so a plan that lands on another instance simply takes the full time.
- Finding routes ahead costs one extra TomTom request whenever the places, the load or the departure hour change after both places were chosen. TomTom's free tier allows 2,500 requests a day.
- TomTom, Open-Meteo, Photon, OpenFreeMap, Vercel Hobby and Cloudflare Workers are free tiers with their own limits. Open-Meteo allows 600 weather points a minute and 10,000 a day, and one trip uses 150 to 513 of them. When that limit is reached the app says the weather service is busy, counts down and tries again by itself.

## API

JSON, snake_case, UTC timestamps ending in `Z`.

| Endpoint | What it does |
| --- | --- |
| `GET /api/health` | `{"status": "ok", "time": "…"}` |
| `GET /api/geocode/suggest?q=1600 penn` | Up to six place suggestions for 3 to 120 characters. TomTom's search-as-you-type first, Photon if TomTom cannot answer. Countries, states and counties are left out. The page asks only for what its own city list does not hold. |
| `POST /api/plan` | Routes, checkpoints, risk, recommendation and the heatmap grid for one trip. |
| `POST /api/plan/prepare` | Takes the same body and answers `204`. It finds the trip's routes ahead of the plan and keeps them for 10 minutes. |
| `POST /api/heatmap` | 49 hourly severity values for each grid point of a plan. |

`POST /api/plan` takes:

```json
{
  "origin": { "label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244 },
  "destination": { "label": "Denver, CO", "lat": 39.7392, "lon": -104.9849 },
  "depart_at": "2026-12-08T14:00:00-06:00",
  "load_lb": 42000,
  "interval_mi": 25
}
```

and returns `trip`, `sampling`, `routes`, `recommendation`, `heatmap` and `warnings`. Each route has `segments` (coloured line pieces), `checkpoints` (position, ETA, raw weather, level, load rule) and a `summary` (miles by level, average risk, worst level). A `Server-Timing` header says how long routing, weather and computing took.

A client that sends `Accept: application/x-ndjson` gets the plan as two lines of JSON instead. The first, `{"event": "routes", …}`, is sent as soon as the routes are found and holds each route's line, distance and drive time. The second is `{"event": "plan", "plan": {…}}`, or `{"event": "error", "error": {…}}` if the weather could not be read.

`POST /api/heatmap` takes the `start`, `hours` and `points` from the plan's `heatmap` block plus `load_lb`.

Every error has the same shape, and `message` is the text shown to the driver:

```json
{
  "error": {
    "code": "invalid_request",
    "message": "Please check the highlighted fields.",
    "details": { "load_lb": "Load weight must be a whole number from 0 to 80,000 lb." },
    "retry_after_s": null
  }
}
```

`retry_after_s` is set when a provider says how long to wait. The page counts down and asks once more by itself.

| Code | HTTP | Message |
| --- | --- | --- |
| `invalid_request` | 400 | Please check the highlighted fields. |
| `same_location` | 400 | Origin and destination are the same place. |
| `not_found` | 404 | Not found. |
| `method_not_allowed` | 405 | Method not allowed. |
| `no_route_found` | 422 | No truck route was found between these places. |
| `route_too_long` | 422 | This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving. |
| `rate_limited` | 429 | Too many requests. Please wait a moment and try again. |
| `internal_error` | 500 | Something went wrong on our side. Please try again. |
| `routing_unavailable` | 502 | The routing service is unavailable right now. Please try again shortly. |
| `weather_unavailable` | 502 | The weather service is unavailable right now. Please try again shortly. |
| `geocoding_unavailable` | 502 | Place search is unavailable right now. Please try again shortly. |
| `routing_rate_limited` | 503 | The routing service is busy. Please try again in a minute. |
| `weather_rate_limited` | 503 | The weather service is busy. Please try again shortly. |
| `upstream_timeout` | 504 | A data provider took too long to answer. Please try again. |

## Run it locally

You need Python 3.12, [`uv`](https://docs.astral.sh/uv/), Node 22 or newer and a free [TomTom API key](https://developer.tomtom.com).

```bash
cp .env.example .env          # then put your TomTom key in it

cd backend
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt
cd ../frontend
npm install
npx playwright install chromium   # once, for the browser tests
cd ..
```

Start the two servers in separate terminals and open http://127.0.0.1:5173:

```bash
backend/.venv/bin/python backend/manage.py runserver 8000
cd frontend && npm run dev
```

Without a TomTom key every plan fails with "The routing service is unavailable right now", and the server log says the key is missing. Cities are still found, from the page's own list; addresses are then searched by Photon alone, which is slow. Weather needs no key.

### Environment variables

`.env` is git-ignored. `.env.example` lists every name.

| Name | Needed for | Meaning |
| --- | --- | --- |
| `TOMTOM_API_KEY` | any real plan | TomTom routing and place search |
| `DJANGO_DEBUG` | local runs | `true` locally. Off when unset. |
| `VERCEL_TOKEN`, `VERCEL_SCOPE` | deploying | Vercel login and team slug |
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | deploying | Cloudflare login for the relay |
| `WEATHER_RELAY_KEY`, `RELAY_URL`, `PROD_DJANGO_SECRET_KEY` | deploying | Leave empty. `scripts/deploy.sh` generates them and writes them back. |

Local runs call Open-Meteo directly. Do not put `OPEN_METEO_BASE_URL` in `.env`; it is set only on Vercel.

## Tests

```bash
cd backend
.venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .

cd ../frontend
npm run lint && npm run typecheck && npm test && npm run build
npm run e2e
```

- **Backend tests** cover every threshold boundary, the load rules, checkpoints and ETAs, scoring, the recommendation, the corridor grid, the three provider clients (with mocked HTTP), the services and every API error.
- **`npm run lint`** runs Oxlint and checks formatting with Prettier. `npm run typecheck` checks the app, the unit tests and the browser tests.
- **`npm run e2e`** runs the browser tests against a local Vite server with a mocked API and a blank basemap. It needs no key and no network.
- No unit or browser test calls a real provider. These do, on purpose:

```bash
backend/.venv/bin/python backend/scripts/check_providers.py        # each provider once
backend/.venv/bin/python backend/scripts/check_live.py http://127.0.0.1:8000
cd frontend
E2E_BASE_URL=https://truck-weather-routing-two.vercel.app npm run e2e:live
E2E_BASE_URL=https://truck-weather-routing-two.vercel.app npm run e2e:docs   # retakes the screenshots
```

## Deploy

```bash
./scripts/deploy.sh            # relay, API, frontend, in that order
./scripts/deploy.sh frontend   # or one part: relay | api | frontend
```

The script generates the relay key and the Django secret on first use, sets the API's variables on Vercel, writes the API's address into `frontend/vercel.json`, and finishes only when `/api/health` answers through the site. It is safe to run again.

## Attribution

- Routing and place search by [TomTom](https://developer.tomtom.com/).
- Weather data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Basemap by [OpenFreeMap](https://openfreemap.org/), with [OpenMapTiles](https://openmaptiles.org/) and © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- The land's colours and relief are [Natural Earth](https://www.naturalearthdata.com/) shaded relief, which is in the public domain, served by OpenFreeMap.
- City names from [GeoNames](https://www.geonames.org/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Place search also by [Photon](https://photon.komoot.io/).
- The typeface is [Encode Sans](https://github.com/thundernixon/Encode-Sans), under the SIL Open Font License.
