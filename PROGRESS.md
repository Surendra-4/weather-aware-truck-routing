# Progress

## Current status
- Live: https://truck-weather-routing-two.vercel.app (API: https://truck-weather-routing-api-zeta.vercel.app; the weather relay is a Cloudflare Worker whose address is `RELAY_URL` in `.env`).
- A review on 2026-12-09 (`REVIEW.md`, not committed) found the map missing, a recommendation bug and a broken deploy path. Its must-fix items are done and the app is deployed.
- Next step: the "Should fix" list in `REVIEW.md`, starting with S4 (plan computing time), S27 (10-mile sampling refused for Chicago to Denver) and S10 to S14 (form and phone layout).

## Done
- M0.1 repository hygiene — c754ecf
- M0.2 Django skeleton and health API — e9fdc9f
- M0.3 React/Vite frontend skeleton — 9bf45ee
- M0.4 provider smoke checks — 52d1db4. Run for real on 2026-12-09: all six pass (see M0 below).
- M1.1 relay worker and deployment orchestration — 83e4cc1. Deployed and checked on 2026-12-09.
- M1.2 public GitHub repository — 53e4136
- M1.3 API deployed on Vercel — 4f2ad1c (fallback: explicit `backend/vercel.json`)
- M1.4 frontend deployed, deploy path made safe — 6918ee6, 4f2ad1c, 775441b
- M2–M4 domain logic, providers, services, serializers, and API — ed9fc0f
- M2.6 recommendation: a route with No Travel miles never beats one without — 8c9cf10
- M4.4 fixtures, now with routes that diverge and weather that changes by hour, and the contract test — 9be1f6e, 35b9b1f, 8d09f43, 6266fbb
- M5.3, M5.4 real MapLibre map: routes, checkpoints, popup, badges, pins, legend — a1940a8
- M6.1–M6.3 heatmap layer, frame blending, slider wired straight to the map — a1940a8
- M5.6, M6.5 live browser test and heatmap retry — e4b9c6e
- M7.2 lazy MapLibre loading and production chunk split — fb1381d
- M7.3 CI — c562ea4
- M7–M9 README and walkthrough — c562ea4, updated with the live URL and screenshots on 2026-12-09
- M7.4 documented throttle errors — 9b5084f
- M8.2 project instructions committed — 53e4136

## Deviations from the plan
- **Vercel did not detect Django.** The first API deploy answered 404 for every path. Used the pre-approved fallback in §9.6: `backend/vercel.json` builds `config/wsgi.py` with `@vercel/python`.
- **`vercel env rm` cannot be scripted any more.** The current CLI (68.9) asks a person to confirm a removal. `deploy.sh` now sets variables with `vercel env add --environment production --force`, value on stdin. This is the §9.6 fallback for a rejected CLI command.
- **Production address.** `deploy.sh` reads it from the deploy output (`productionUrl`). Parsing `vercel inspect` picked the per-deployment address for the frontend, which sits behind Vercel's login. The names `truck-weather-routing` and `truck-weather-routing-api` were taken on `vercel.app`, so Vercel assigned `-two` and `-api-zeta`.
- **Cloudflare token.** Created from the "Edit Cloudflare Workers" template without its zone permission, limited to one account. The relay uses `workers.dev` and needs no zone.
- **Build and tests.** `npm run build` checks the app and Vite config only; `tsconfig.test.json` checks the unit and browser tests under `npm run typecheck`. The plan had one `tsc -b` for everything, which fails on Vercel because `e2e/` is not uploaded.
- **M6.3 long-task limit is recorded, not asserted.** The browser test asserts the time our own code takes per heatmap update (under 4 ms; measured 0.04 to 0.07 ms) and that many hour changes inside one frame cause one redraw. Long tasks depend on how fast the test machine draws with software GL, so they are written to the test's annotations instead.
- **Level colours** now follow §10.2. The earlier palette made Moderate, High and Severe hard to tell apart on a line.
- **Layout.** The side panel is a column beside the map, not an overlay, so the camera is fitted with even padding rather than the 420 px left padding in §10.3. The narrow-screen bottom sheet (§10.1) is still not built.
- **Heatmap retry (not in the plan).** A heatmap request with no answer in 12 s is sent once more. See "Hosted site" below for why.
- Still missing from the plan: `check_live.py`, the `Notices` and `Attribution` components, the retry countdown, most of the M2–M4 test files, the M7.1 phone tests, and `e2e:docs`. All are listed in `REVIEW.md`.

## Blocked
- Nothing.

## Needs the user
- The Vercel and Cloudflare tokens in `.env` are both named `truck-routing-deploy` and expire on 2027-01-08. Create new ones to deploy after that.
- Record the optional walkthrough video from the script in `docs/WALKTHROUGH.md`.
- Decide on S27 in `REVIEW.md`: it changes decision D7.

## Milestone self-checks
- **M0 (2026-12-09, real providers).** `check_providers.py`: TomTom Chicago to Denver 3 routes, 10,785 points in the first, 115 progress entries, 4.1 s. New York to Los Angeles: HTTP 200, 3 routes, 5.6 s. Photon: 200, "Chicago" in the top 3. TomTom geocode: 5 results with positions. Open-Meteo: 3 points × 7 hours, `X-RateLimit-Cost` 3.0. Basemap: 200, has glyphs, fonts Noto Sans Regular, Bold and Italic.
- **M1.** Relay check passes: `/health` 200, no key 403, 2 points with the key, `x-ratelimit-remaining` 598 (its own quota). API `/api/health` returns the JSON with `time`. The site returns the app and `/api/health` through the rewrite. `./scripts/deploy.sh` ran all three parts a second time without error.
- **M2.** 15 backend tests pass. Outside the test suite, 107 boundary cases for the risk, load, severity, checkpoint and ETA rules all gave the expected result (listed in `REVIEW.md`).
- **M3.** Real plans through the API: Chicago to Denver, New York to Los Angeles (stepped up to 50 miles), Chicago to Evanston (2 checkpoints per route), Chicago to Milwaukee leaving in one minute, Chicago to Honolulu (`no_route_found`), and a departure 9 days 20 hours ahead. TomTom accepts all three fallback requests. Mocked client tests are still missing.
- **M4.** Hand check of three real checkpoints: gust 59.1 mph is No Travel for any load; gust 47.0 mph at 42,000 lb is No Travel (L2); gust 42.3 mph at 42,000 lb is Severe (L3). Fixture contract test passes.
- **M5–M6.** `npm run lint` (3 warnings, all in files not touched here), `typecheck`, 28 unit tests, build, and 19 mocked browser tests pass. MapLibre is in its own chunk (1,029 KB, 273 KB gzipped) with its stylesheet. Screenshots inspected at 1440×900 and 390×844.
- **M6.3 performance.** Sweeping the slider from 0 to 48 in quarter-hour steps, one per frame, on a real GPU (Apple M1, Metal) with the real Chicago to Denver heatmap: mean frame 16.6 ms, 95th percentile 17.5 ms, worst 17.6 ms, no long tasks, 0.04 ms per heatmap update. Software GL gave the same numbers.
- **Hosted site.**
  - Chicago to Denver: 7 to 11 s (target for the long trip was 30 s). New York to Los Angeles: 31.7 s, 92 KB gzipped (target 30 s, missed; S4 in `REVIEW.md` is the fix). Heatmap: 0.4 to 0.9 s.
  - `npm run e2e:live` passed 2 of 4 runs before the heatmap retry was added. Both failures were the heatmap request timing out at the network level; the page showed "Heatmap unavailable" with Retry, as designed. From this network about 0.5% of requests to the `vercel.app` edge stall for about 18 s, including requests for a static file, on both the site and the API address. The Cloudflare relay and vercel.com showed none in 300 requests each. The heatmap retry was added for this.
  - Measuring that took about 2,000 requests in a few minutes, after which Vercel showed its security checkpoint to this machine on the site address for about 15 minutes. Do not repeat that. Once it lifted, `npm run e2e:live` passed against the final deployment, which carries the heatmap retry.
- **CI.** Green on GitHub for commit e09101c: Ruff, 15 backend tests, lint, type-check, 28 unit tests, build and 19 browser tests.

## Requirement audit
| ID | Status | Evidence |
|---|---|---|
| R1 React + Django | Met | Both build and run; live site |
| R2–R4 inputs | Met | Form; validation probes in `REVIEW.md`; `test_api_validation.py` |
| R5 three routes | Met | Real TomTom plans (M3 above). No mocked test yet |
| R6 sampling 10 / 25 / 50 | Met, with S27 | `test_domain.py`; real plans; Chicago to Denver at 10 is stepped up to 25 |
| R7 ETA at each checkpoint | Met | `test_domain.py`; hour-selection probe |
| R8 risk and load rules | Met | `test_domain.py`; 107 boundary cases; three real hand checks |
| R9 recommendation | Met | `test_recommend.py`, `test_domain.py`; live plan decided on "No Travel miles: A 0, B 250, C 175" |
| R10 routes on a map | Met | `e2e/routes.spec.ts`; `docs/screenshots/02-results.png` |
| R11 checkpoints | Met | `e2e/routes.spec.ts` (feature counts, click) |
| R12 risk levels | Met | Segment and checkpoint colours, legend (`e2e/map.spec.ts`), cards, table |
| R13 ETAs | Met | Popup, ETA labels (live basemap only), table |
| R14 route summaries | Partly | Badges and cards show distance, time and worst level. Miles by level and average risk are in the API but not on screen (S12) |
| R15 heatmap along the corridor | Met | `e2e/heatmap.spec.ts`; `docs/screenshots/04-heatmap-hour-18.png` |
| R16 0–48 hour slider | Met | `e2e/heatmap.spec.ts`, `ForecastSlider.test.tsx` |
| R17 third-party APIs | Met | `check_providers.py` |
| K1–K3, L1–L3 | Met | As R8 |
| P1–P4 | Met | `test_recommend.py`, `test_domain.py`; S1 (tie tolerance on floats) is open |
| DEL1 GitHub repository | Met | Public |
| DEL2 hosted application | Met | URL above; `e2e/live.spec.ts` |
| E1–E4 | See `REVIEW.md` section 4 | |
| G1 correctness over features | Met | Nothing beyond the plan except the heatmap retry |
