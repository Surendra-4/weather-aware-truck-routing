# Weather-Aware Truck Routing

Weather-Aware Truck Routing helps a driver compare truck routes using forecast weather, cargo weight, and travel time. Enter an origin, destination, departure time, load weight, and a 10, 25, or 50 mile weather sampling interval. The app returns up to three truck routes with checkpoint ETAs, weather values, risk levels, route summaries, a recommendation, and a corridor heatmap with a 0–48 hour forecast slider.

## Live application

**https://truck-weather-routing-two.vercel.app**

Enter two places in North America, for example Chicago and Denver, and press "Plan my route". A plan for that trip takes 7 to 11 seconds, of which TomTom needs about 4 to compute three truck routes.

![Three truck routes from Chicago to Denver coloured by risk level, with the forecast heatmap underneath](docs/screenshots/02-results.png)

The map shows every route coloured by risk level, with the selected route drawn wider and its checkpoints labelled with their ETAs. Click a route, a badge or a route card to select it. Click a checkpoint, or a row in the table, to see its raw wind, gust, rain and snow values beside the level they produce. The forecast slider moves the heatmap from the departure hour to 48 hours later.

The API is a second Vercel project at `https://truck-weather-routing-api-zeta.vercel.app`, and the weather relay is a Cloudflare Worker. The site reaches the API through a same-origin `/api` rewrite.

## Architecture

```text
React + TypeScript + MapLibre
          │ same-origin /api/*
          ▼
Django REST API (stateless)
  ├─ serializers and views
  ├─ services for planning and heatmaps
  ├─ pure domain rules and geometry
  └─ provider clients
       ├─ TomTom truck routing and geocoding
       ├─ Photon place suggestions
       └─ Open-Meteo through the Cloudflare Worker relay
```

The API keeps no database. Successful provider responses use Django's in-memory cache as an optimization. The frontend calls `/api/plan` for routes and `/api/heatmap` for the 49 hourly severity values at each corridor cell. Vite proxies `/api` to Django during local development. Vercel rewrites the same path to the API project in production.

## How risk and recommendation work

Wind uses the higher of sustained wind and gust. Checkpoint risk is the worst of wind, rain, and snow after the cargo-load rules are applied.

| Factor | Low | Moderate | High | Severe | No travel |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wind (mph) | `<25` | `25–34` | `35–44` | `45–54` | `≥55` |
| Rain (in/hr) | `<0.10` | `0.10–0.249` | `0.25–0.499` | `0.50–1.00` | `>1.00` |
| Snow (in/hr) | `<0.5` | `0.5–0.99` | `1.0–1.99` | `2.0–3.0` | `>3.0` |

A load above 30,000 lb changes 45–54 mph wind to No Travel. A load above 40,000 lb changes 35–44 mph wind to Severe. The recommendation compares No Travel miles, Severe miles, High miles, average risk within a 0.05 tie tolerance, and then travel time. Provider order breaks a complete tie.

The heatmap uses a continuous 0–1 severity derived from the same thresholds. It displays the departure hour through 48 hours after departure. Sampling uses the truck's estimated arrival time at each checkpoint. ETAs assume continuous driving with no rest breaks.

## API reference

`GET /api/health` returns the API status and UTC time.

`GET /api/geocode/suggest?q=chic` returns up to six Photon suggestions and falls back to TomTom when Photon fails or returns no matches.

`POST /api/plan` accepts this shape:

```json
{
  "origin": {"label": "Chicago, IL", "lat": 41.8756, "lon": -87.6244},
  "destination": {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9849},
  "depart_at": "2026-12-08T14:00:00-06:00",
  "load_lb": 42000,
  "interval_mi": 25
}
```

The response contains `trip`, `sampling`, `routes`, `recommendation`, `heatmap`, and `warnings`. Each route contains geometry segments, checkpoints, ETAs, raw weather values, risk levels, and a summary of miles by risk level.

`POST /api/heatmap` accepts `start`, `hours: 48`, `load_lb`, and one to 150 `[latitude, longitude]` points. It returns 49 UTC timestamps and one severity row per point.

All errors use this envelope:

```json
{"error":{"code":"invalid_request","message":"Please check the highlighted fields.","details":{},"retry_after_s":null}}
```

## Local setup

Requirements are Python 3.12, `uv`, Node 22 or newer, and npm.

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install -r requirements-dev.txt
cd ..
cd frontend
npm install
npx playwright install chromium   # once, for the browser tests
```

Create `.env` from `.env.example` and put your TomTom key in it. Without a key every plan fails with "The routing service is unavailable right now", because TomTom rejects the request. Place suggestions and weather work without any key: Photon and Open-Meteo need none. Local runs call Open-Meteo directly, so do not add `OPEN_METEO_BASE_URL` to `.env`.

Start the services in separate terminals:

```bash
backend/.venv/bin/python backend/manage.py runserver 8000
cd frontend && npm run dev
```

Open `http://127.0.0.1:5173`.

## Environment variables

`.env.example` lists the complete set of names. Secrets stay in `.env`, which is ignored by git.

- `TOMTOM_API_KEY` routes and geocodes truck trips.
- `VERCEL_TOKEN` and optional `VERCEL_SCOPE` deploy the API and frontend.
- `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` deploy the relay.
- `DJANGO_DEBUG` controls Django debug mode.
- `RELAY_URL` and `WEATHER_RELAY_KEY` connect production Django to the relay.
- `PROD_DJANGO_SECRET_KEY` becomes the production `DJANGO_SECRET_KEY`.

## Tests and deployment

```bash
cd backend
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
cd ../frontend
npm run lint
npm run typecheck
npm test
npm run build
npm run e2e
```

`npm run typecheck` checks the app, the unit tests and the browser tests. `npm run e2e` runs the browser tests against a local Vite server with a mocked API and a blank basemap, so it needs no key and no network. `E2E_BASE_URL=https://truck-weather-routing-two.vercel.app npm run e2e:live` plans a real trip on the hosted site.

Deploy all three production pieces with `./scripts/deploy.sh`. Use `relay`, `api`, or `frontend` to deploy one piece. The script generates the relay key and the Django secret on first use, writes them to `.env`, and finishes only when `/api/health` answers through the site.

## Assumptions and limits

- Forecast values are selected at each checkpoint's ETA rounded up to the next UTC hour.
- A route is rejected above 6,000 miles or 96 hours of driving.
- A trip with more than 120 samples steps up to the next allowed interval and explains the adjustment in the response.
- Cargo weight is sent to TomTom as cargo plus a 35,000 lb empty truck, capped at 80,000 lb gross.
- No rest breaks, fuel stops, traffic incidents, or driver-hours rules are added to ETAs.
- Open-Meteo, Photon, OpenFreeMap, Vercel Hobby, and the Cloudflare Worker are free-tier services with provider quotas and availability limits.
- Routes are North America focused and do not handle dateline crossings.
- Caches are process-local and may be lost when a serverless instance restarts.

## Attribution

Routing and geocoding use [TomTom](https://developer.tomtom.com/). Forecast weather uses [Open-Meteo](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The basemap uses [OpenFreeMap](https://openfreemap.org/), [OpenMapTiles](https://openmaptiles.org/), and [OpenStreetMap](https://www.openstreetmap.org/copyright). Place suggestions use [Photon](https://photon.komoot.io/).

## Walkthrough

See [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) for the guided tour, code tour, and short demo script.
