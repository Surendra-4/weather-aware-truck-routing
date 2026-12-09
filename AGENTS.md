# Rules for any AI working in this repo

## Read first, every session
1. `ASSIGNMENT.md` — the original brief. It is the source of truth for requirements and evaluation weights.
2. `PLAN.md` — the build plan. Follow it.
3. `PROGRESS.md` — what is done, what changed, what is blocked.

## How to work
- Work on one step at a time, in the order given in `PLAN.md`.
- After each step: run that step's verification/tests, then commit with git using the step number in the message (e.g. `M2.3: <what you did>`), then update `PROGRESS.md`.
- Never mark a step done if its verification fails.
- Correctness and clarity come before extra features. Do not add features, libraries or files the plan doesn't call for unless they are needed to make a step work. If you do, record it under "Deviations" in `PROGRESS.md` with the reason.
- Do not edit `ASSIGNMENT.md`. Only edit `PLAN.md` if the user tells you to.

## When something doesn't work
- If the plan is wrong, unclear, or impossible as written: STOP. Do not redesign or work around it.
- Write the problem under "Blocked" in `PROGRESS.md` (what you tried, what happened, what you think the options are) and tell the user.

## Things only the user can do
- If a step needs something only the user can provide (an account sign-up, an API key, a hosting login, a payment method), do not fake it or skip it silently. Add it under "Needs the user" in `PROGRESS.md`, continue with any steps that don't depend on it, and tell the user at the end.

## Secrets
- Never commit API keys. Use environment variables, a `.env` file listed in `.gitignore`, and a committed `.env.example` with placeholder values.

## Project specifics

**Stack**
- Backend: Django 5.2 LTS + Django REST Framework on Python 3.12 (`uv venv --python 3.12`), in `backend/`. No database.
- Frontend: React + TypeScript on Vite, plain CSS, MapLibre GL JS used directly (no React map wrapper), in `frontend/`.
- Weather relay: a Cloudflare Worker in `relay/`.
- Hosting: two Vercel projects (API and frontend). The frontend rewrites `/api/*` to the API project.

**Versions** (pin the exact versions that install in M0.2 and M0.3)
- Python 3.12, Django 5.2.x LTS, Django REST Framework 3.x, `requests`, `python-dotenv`.
- Node 22 or newer (25 is installed), React 19, Vite and TypeScript from the `react-ts` template, `maplibre-gl` 5.x.
- Dev tools: `pytest`, `pytest-django`, `responses`, `ruff`; Oxlint, Prettier, Vitest, Testing Library, Playwright (Chromium).

**Folder layout** (full tree in `PLAN.md` section 11)
- `backend/config/` Django settings, URLs, WSGI.
- `backend/planner/` the API app: `domain/` (pure logic), `clients/` (TomTom, Photon, Open-Meteo), `services/` (orchestration), `tests/`.
- `backend/scripts/` live provider checks and the browser-test fixture generator.
- `frontend/src/` with `api/`, `hooks/`, `components/`, `map/`, `lib/`; browser tests in `frontend/e2e/`.
- `relay/` the Cloudflare Worker. `scripts/deploy.sh` deploys everything. `docs/` holds the walkthrough.
- `frontend/src/data/cities.json` is the city list the place fields search. `scripts/build_cities.py` builds it from two GeoNames files, which are downloaded when needed and not kept in the repository.

**How to run locally**
- Backend setup: `cd backend && uv venv --python 3.12 .venv && uv pip install -r requirements-dev.txt`
- Backend server: `backend/.venv/bin/python backend/manage.py runserver 8000`
- Frontend: `cd frontend && npm install && npm run dev` (Vite proxies `/api` to port 8000)
- Local runs call Open-Meteo directly; leave `OPEN_METEO_BASE_URL` unset.

**How to test** (run before every commit that touches that side)
- Backend: `cd backend && .venv/bin/pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
- Frontend: `cd frontend && npm run lint && npm run typecheck && npm test && npm run build`
- Browser tests with a mocked API: `cd frontend && npm run e2e`
- Browser tests against the live site: `cd frontend && E2E_BASE_URL=https://<app-domain> npm run e2e:live`

**How to deploy**
- `./scripts/deploy.sh` deploys the relay, the API and the frontend, in that order. `./scripts/deploy.sh api` deploys one part. Steps are in `PLAN.md` M1 and M8.

**Decisions the user has already made — do not change or re-ask**
- The driver picks the sampling interval: 10, 25 or 50 miles.
- ETAs assume continuous driving with no rest breaks.
- Wind risk uses the higher of sustained wind and gust.
- Free services only, no credit card.
- Production weather calls go through the Cloudflare Worker relay.
- The GitHub repository is public.
- The sampling interval steps up when all the routes of a plan together need more than 360 intervals (`MAX_INTERVALS_PER_PLAN`). `PLAN.md` says 120 for the longest route; the user confirmed the change on 2026-12-09 (deviation D7 in `PROGRESS.md`).
- Encode Sans is served by the site itself, from `frontend/src/assets/fonts/`, not from Google Fonts.
- Routes are looked for as soon as both places are chosen (`POST /api/plan/prepare`). The user was told what it costs in TomTom requests and said to keep it (2026-12-09).
- Place search finds cities in a list the page holds, built from GeoNames; the user approved the download on 2026-12-09.
- The panel is two-toned: the trip form on a dark block, the answer on cream "chart paper" (`.ask` and `.panel` in `frontend/src/App.css`, tokens in `index.css`). The user chose it from four treatments on 2026-12-09.
- The map's ground is the land in its natural colours (`frontend/src/map/earthLayer.ts`). The user asked for it and chose its strength, the fullest of three, from a comparison on 2026-12-09.
- Place search on the server asks TomTom first and Photon second. The user was told it spends TomTom requests and said to keep it (2026-12-09).

**Code rules**
- All risk, scoring and recommendation logic lives in `backend/planner/domain/` as pure functions with no Django or HTTP imports. Do not copy thresholds into the frontend.
- Thresholds and limits live in `backend/planner/domain/constants.py` and `risk.py` only.
- Risk level identifiers are `low`, `moderate`, `high`, `severe`, `no_travel` everywhere.
- API JSON is snake_case; timestamps are UTC ISO-8601 ending in `Z`; units are miles, mph, lb, inches per hour.
- Map updates go through `frontend/src/map/MapController.ts`, never through React state.
- Services take the current time and the provider functions as parameters, so tests pass fakes and a fixed time.
- User-facing error text is written once, in Django (`PLAN.md` §8). The frontend shows `error.message`.
- A plan is two steps, `find_routes` and `finish_plan` in `backend/planner/services/plan_trip.py`. The page asks for it as a stream (`Accept: application/x-ndjson`) and shows the routes between the two; anything else gets the one JSON document of `PLAN.md` §8.
- Do not add a `pyproject.toml` under `backend/`.

**Third-party APIs**
- Unit tests and browser tests never call a real provider. Use mocks and the hand-made fixtures.
- Real providers are called only by `backend/scripts/check_providers.py`, `backend/scripts/check_live.py`, `npm run e2e:live` and `npm run e2e:docs`.
- Do not store recorded TomTom responses in the repository.
- Open-Meteo: at most 300 points per request, requests in sequence, never in parallel.
- Never log a request URL that contains an API key.
- Place search on the server asks TomTom's search-as-you-type first and Photon second. `PLAN.md` has them the other way round; Photon's public server proved too slow (2 to 7 s). Each search is one of TomTom's 2,500 free requests a day, so the page asks only for what its city list does not hold.

**Secrets**
- In `.env`: `TOMTOM_API_KEY`, `VERCEL_TOKEN`, `VERCEL_SCOPE`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `DJANGO_DEBUG`, and three the builder adds: `RELAY_URL`, `WEATHER_RELAY_KEY`, `PROD_DJANGO_SECRET_KEY`.
- Never put `OPEN_METEO_BASE_URL` in `.env`. It is set only on Vercel, from `RELAY_URL`. The full table is in `PLAN.md` §9.5.
- Load them with `set -a; source .env; set +a`. Pass them through the environment, not as command-line flags. Never print them. Checks that need a key go through the Python scripts, not `curl`.
- Before the first push and before the final push, search the git history for each secret's first 8 characters.

**Pushing and deploying**
- Push to GitHub at the end of every milestone once the repository exists (M1.2).
- Redeploy at the steps the plan names (M1, M4.4, M5.6, M6.5, M8.1) and check the live URL each time.

**Fallbacks**
- `PLAN.md` §9.6 lists pre-approved fallbacks. Using one is following the plan; note it in `PROGRESS.md` and continue.
- A check marked "target" in `PLAN.md` depends on a third party's speed. Missing it is recorded, not a blocker.
