# Progress

## Current status
- Live: https://truck-weather-routing-two.vercel.app (API: https://truck-weather-routing-api-zeta.vercel.app; the weather relay is a Cloudflare Worker whose address is `RELAY_URL` in `.env`).
- A review on 2026-12-09 (`REVIEW.md`, not committed) listed 7 must-fix, 27 should-fix and 13 nice-to-have findings. All are fixed and deployed except N13 (a finer heatmap grid), which was tried and taken back: see "Deviations".

## Done
- M0.1 repository hygiene — c754ecf
- M0.2 Django skeleton and health API — e9fdc9f
- M0.3 React/Vite frontend skeleton — 9bf45ee
- M0.4 provider smoke checks — 52d1db4, run for real on 2026-12-09
- M1.1 relay worker — 83e4cc1, deployed and checked on 2026-12-09
- M1.2 public GitHub repository — 53e4136
- M1.3 API on Vercel — 4f2ad1c
- M1.4 frontend on Vercel, deploy path made safe — 6918ee6, 4f2ad1c, 775441b
- M2.1–M2.7 domain logic — ed9fc0f, reworked in 583e80e and 3a4310a (recommendation fix 8c9cf10)
- M3.1–M3.3 provider clients — ed9fc0f, reworked in 583e80e, progress-knot fix f6b8cd6
- M4.1–M4.3 services, endpoints, validation, errors, throttling — ed9fc0f, reworked in 583e80e
- M4.4 fixtures, contract test, `check_live.py` — 9be1f6e, 6266fbb, 4854234
- M2–M4 test suite, one file per area — f6b8cd6
- M5.1, M5.2 API client, types, formatters, trip form and place field — d80cf2a
- M5.3, M5.4 MapLibre map: routes, checkpoints, popup, badges, pins — a1940a8
- M5.5 results panel and plan state — d80cf2a
- M5.6, M6.5 live browser test — e4b9c6e
- M6.1–M6.3 heatmap data, layer and slider — a1940a8, d80cf2a
- M7.1 phone layout and error states — d80cf2a
- M7.2 Server-Timing, compute-time test, MapLibre in its own chunk — fb1381d, 583e80e, f6b8cd6
- M7.3 CI — c562ea4
- M7.4 code quality sweep — 583e80e, d80cf2a
- M9.1, M9.2 README, walkthrough and the screenshot test — 4854234 and this commit

## Deviations from the plan
- **D7, sampling interval.** The plan steps the interval up when the longest route needs more than 120 intervals. That refused 10-mile sampling for Chicago to Denver, the plan's own example, because TomTom's third option is a 1,340-mile detour. The interval now steps up when all routes together need more than 360 intervals (`MAX_INTERVALS_PER_PLAN`). A plan still uses at most 363 checkpoints. The notice reads "This trip's route options total N miles, …". PLAN.md was not edited.
- **Heatmap cells stay at 150, as the plan says.** A grid of up to 400 cells was built and removed again. It made nearly every plan cost about 550 weather points, and Open-Meteo allows 600 a minute and 10,000 a day: one plan a minute and about 18 a day. `check_live.py` hit that limit on its second trip. With 150 cells a typical trip uses about 300 points. The price is large cells on long trips (103 km for Chicago to Denver).
- **`sampling.reason` is not repeated in `warnings`.** The plan's contract lists only two warnings; the earlier code sent the notice in both places.
- **Recommendation ranks.** `recommend()` returns routes in their original order with `rank` set, which is the order the API sends.
- **Simplifying to 3,000 points.** Each further pass simplifies the previous result rather than the full line. It is far quicker and stays within the doubled tolerance.
- **Corridor sampling.** Samples are taken every half cell along the route's length rather than per segment, and covered cells are found a row at a time. The result follows the rule in §6.9.
- **`DEBUG` and the secret key.** Debug is off unless `DJANGO_DEBUG` asks for it. A missing secret key stops a Vercel deployment (`VERCEL` is set there) but not a local run, so tests need no `.env`.
- **Styling.** Plain CSS. Tailwind was installed but never used, so it was removed, and AGENTS.md's stack lines were updated.
- **Prettier** was added as a development tool, checked by `npm run lint`, because most of the frontend had been written as single long lines.
- **Layout.** The panel is a column beside the map, not an overlay. The forecast slider floats over the map at the bottom on every screen size, and the camera keeps routes clear of it and of the legend. Under 1024 px the panel is a sheet under the map (not over it) that folds to its 56 px handle.
- **Build and tests.** `npm run build` checks the app and the Vite config; `tsconfig.test.json` checks the unit and browser tests under `npm run typecheck`. One `tsc -b` for everything fails on Vercel, where `e2e/` is not uploaded.
- **M6.3 long tasks are recorded, not asserted.** The browser test asserts the time our own code takes per heatmap update (under 4 ms; measured 0.04 to 0.07 ms) and that many hour changes inside one frame cause one redraw.
- **Request retries (not in the plan).** A heatmap request with no answer in 12 s is sent once more. A plan request with no answer in 90 s is reported as unreachable.
- **Deploying.** Vercel did not detect Django, so `backend/vercel.json` builds `config/wsgi.py` with `@vercel/python` (§9.6). The current Vercel CLI asks a person to confirm removing a variable, so `deploy.sh` sets variables with `env add --force`. It reads the production address from the deploy output and checks `/api/health` through the site before finishing. The names `truck-weather-routing` and `truck-weather-routing-api` were taken on `vercel.app`; Vercel assigned `-two` and `-api-zeta`.
- **Cloudflare token.** From the "Edit Cloudflare Workers" template without its zone permission, limited to one account.
- **Level colours** follow §10.2.
- **Not built:** M6.4, the optional truck position marker.

## Blocked
- Nothing. (For about an hour from 03:00 UTC on 2026-12-09 this machine could not connect to TomTom, Open-Meteo, Photon, Vercel or GitHub, while Cloudflare-hosted services answered. The earlier ~18 s stalls to Vercel were the same network.)

## Needs the user
- The Vercel and Cloudflare tokens in `.env` are both named `truck-routing-deploy` and expire on 2027-01-08. Create new ones to deploy after that.
- Record the optional walkthrough video from the script in `docs/WALKTHROUGH.md`.
- Confirm the change to decision D7 above, or say to put the 120-per-route rule back.

## Milestone self-checks
- **M0 (real providers, 2026-12-09).** `check_providers.py`: TomTom Chicago to Denver 3 routes, 10,785 points in the first, 115 progress entries, 4.1 s. New York to Los Angeles: HTTP 200, 3 routes, 5.6 s. Photon: 200, "Chicago" in the top 3. TomTom geocode: 5 results with positions. Open-Meteo: 3 points × 7 hours, `X-RateLimit-Cost` 3.0. Basemap: 200, has glyphs, fonts Noto Sans Regular, Bold and Italic.
- **M1.** Relay check passes: `/health` 200, no key 403, 2 points with the key, `x-ratelimit-remaining` 598 (its own quota). `./scripts/deploy.sh` ran all three parts twice without error. The site returned the app and `/api/health` through the rewrite.
- **M2–M4.** 755 backend tests pass, Ruff is clean. They cover every row of the M2.3 threshold table, the load rules at 30,000/30,001 and 40,000/40,001 lb, checkpoints and ETAs, scoring, the ten recommendation cases, severity, the corridor grid, the three clients against mocked HTTP, both services, every validation rule and every error code. Outside the suite, 107 boundary cases and 3,951 tie cases were checked by script.
- **M4.4, real providers, local server, after the backend rework.**
  - Chicago to Denver at 25 miles: 7.0 s (TomTom 6.0 s, weather 0.7 s, our computing 0.2 s), 33 KB gzipped, heatmap 366 cells of 50 km in 1.7 s. Repeated: 0.2 s from cache.
  - Chicago to Denver at 10 miles: sampled every 10 miles, 355 checkpoints.
  - New York to Los Angeles at 10 miles: stepped up to 25, 8.0 s (our computing 0.5 s), 75 KB gzipped. Target of 30 s met.
  - Chicago to Honolulu: `no_route_found`.
  - Three checkpoints checked by hand against the brief: gust 59.1 mph is No Travel for any load; gust 47.0 mph at 42,000 lb is No Travel (L2); gust 42.3 mph at 42,000 lb is Severe (L3).
- **M5–M7.** `npm run lint` (Oxlint and Prettier, no warnings), `typecheck`, 69 unit tests, the build, and 43 mocked browser tests pass. MapLibre is in its own chunk (1,029 KB, 273 KB gzipped). Screenshots inspected at 1280×720 with the fixture plan.
- **M6.3 performance.** Sweeping the slider from 0 to 48 in quarter-hour steps on a real GPU (Apple M1, Metal): mean frame 16.6 ms, 95th percentile 17.5 ms, worst 17.6 ms, no long tasks, 0.04 ms per heatmap update.
- **M7.2.** Three 3,000-mile routes of 40,000 points are planned with under 1.5 s of our own computing (asserted in `test_plan_trip.py`).
- **Hosted site (M8.1), final deployment.** `check_live.py https://truck-weather-routing-two.vercel.app` passes:
  - Chicago to Denver at 25 miles: 5.3 s (TomTom 3.4 s, weather 0.3 s, our computing 0.6 s), 32 KB gzipped, heatmap 128 cells of 103 km in 1.2 s. The first deployment took 7 to 11 s.
  - New York to Los Angeles at 10 miles: stepped up to 25, 8.3 s (our computing 1.7 s), 75 KB gzipped. Target of 30 s met; the first deployment took 31.7 s.
  - Hand checks on the live answers: gust 58.8 mph is No Travel; gust 49.7 mph at 42,000 lb is No Travel under load rule L2.
- **Vercel's checkpoint.** During the first deployment, about 2,000 requests in a few minutes (measuring a network stall) made Vercel show its security checkpoint to this machine for about 15 minutes. Do not repeat that. The live checks here use a handful of requests.

## Requirement audit
| ID | Status | Evidence |
|---|---|---|
| R1 React + Django | Met | Both build and run; live site |
| R2–R4 inputs | Met | `TripForm.test.tsx`, `e2e/form.spec.ts`, `test_api.py` |
| R5 three routes | Met | `test_tomtom.py`; real plans in M4.4 above |
| R6 sampling 10 / 25 / 50 | Met | `test_checkpoints.py`, `test_plan_trip.py`; real plans at 10 and 25 miles |
| R7 ETA at each checkpoint | Met | `test_checkpoints.py`, `test_plan_trip.py` (forecast hour of each ETA) |
| R8 risk and load rules | Met | `test_risk.py`; three real hand checks |
| R9 recommendation | Met | `test_recommend.py`; banner in `results.test.tsx`, `e2e/plan.spec.ts` |
| R10 routes on a map | Met | `e2e/routes.spec.ts` |
| R11 checkpoints | Met | `e2e/routes.spec.ts` (feature counts, click, popup) |
| R12 risk levels | Met | Segment and checkpoint colours, legend (`e2e/map.spec.ts`), cards, table |
| R13 ETAs | Met | Popup, table, ETA labels on the live basemap |
| R14 route summaries | Met | Badges and cards (`e2e/plan.spec.ts`, `results.test.tsx`) |
| R15 heatmap along the corridor | Met | `test_corridor.py`, `test_heatmap.py`, `e2e/heatmap.spec.ts` |
| R16 0–48 hour slider | Met | `e2e/heatmap.spec.ts`, `ForecastSlider.test.tsx`, `e2e/responsive.spec.ts` |
| R17 third-party APIs | Met | `check_providers.py` |
| K1–K3, L1–L3 | Met | `test_risk.py` |
| P1–P4 | Met | `test_recommend.py` |
| DEL1 GitHub repository | Met | Public, CI green |
| DEL2 hosted application | Met | URL above; `check_live.py`, `e2e/live.spec.ts` |
| E1–E4 | See `REVIEW.md` | |
| G1 correctness over features | Met | Nothing beyond the plan except the request retries |
