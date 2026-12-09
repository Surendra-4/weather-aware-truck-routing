# Progress

## Current status
- Live: https://truck-weather-routing-two.vercel.app (API: https://truck-weather-routing-api-zeta.vercel.app; the weather relay is a Cloudflare Worker whose address is `RELAY_URL` in `.env`).
- A review on 2026-12-09 (`REVIEW.md`, not committed) listed 7 must-fix, 27 should-fix and 13 nice-to-have findings. All are fixed and deployed except N13 (a finer heatmap grid), which was tried and taken back: see "Deviations".
- On 2026-12-09 the owner asked for a distinct, minimal interface and for redundant code to be removed. The interface was redesigned ("Strip Map", chosen by the owner from three previews) and the backend and frontend were cleaned up: see "Interface redesign and clean-up" below.
- Then the owner said the place fields were slow and showed places that were not close to what was typed. Done and deployed: see "Place search" below. The owner approved downloading the GeoNames city list for it, and said to keep finding routes ahead of the plan.
- Later on 2026-12-09 the owner said that "Plan trip" takes a long time and the page seems to freeze, and asked for a shorter wait and a better one. Both are done and deployed: see "The wait for a plan" below. The owner also confirmed deviation D7 and asked for the font to be served by the site; both are done.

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
- Backend clean-up (owner's request, 2026-12-09) — c99abcf
- Interface redesign and frontend clean-up (owner's request, 2026-12-09) — 6252d8c
- Less computing per plan (owner's request, 2026-12-09) — 7429f77
- The plan as a stream, and routes found ahead of it — 60d8d24, 80ffa31, 193d854
- Encode Sans served by the site; hashed assets cached — 9d0eaf5
- Place search: a city list in the page, TomTom first on the server — 6d206ac, 910ca41
- The land in its natural colours under the map (owner's request, 2026-12-09) — 1af348c
- The panel in two tones (owner's request, 2026-12-09) — ec94a3b

## Deviations from the plan
- **D7, sampling interval.** The plan steps the interval up when the longest route needs more than 120 intervals. That refused 10-mile sampling for Chicago to Denver, the plan's own example, because TomTom's third option is a 1,340-mile detour. The interval now steps up when all routes together need more than 360 intervals (`MAX_INTERVALS_PER_PLAN`). A plan still uses at most 363 checkpoints. The notice reads "This trip's route options total N miles, …". PLAN.md was not edited. **The owner confirmed this on 2026-12-09**; it is listed in AGENTS.md as a decision.
- **Two additions to the API of PLAN.md §8** (owner's request for a shorter wait, 2026-12-09). `POST /api/plan` answers a client that sends `Accept: application/x-ndjson` in two lines, the routes and then the plan; every other client gets the one JSON document of §8, unchanged. `POST /api/plan/prepare` takes a plan request, finds its routes and answers `204`. Details are under "The wait for a plan".
- **Place search asks TomTom first and Photon second** (owner's request for a faster, more relevant search, 2026-12-09). PLAN.md §9.2 has Photon first and a TomTom geocode behind it. Photon's public server took 2 s per search in the morning and 7 s in the afternoon, and the server's limit for it is 3 s. TomTom's search-as-you-type (`/search/2/search`, `typeahead=true`, places, addresses and streets) replaces the geocode call. It spends TomTom's daily quota, which is why the page asks the server as little as it can. **The owner confirmed this order on 2026-12-09.**
- **A city list in the page** (not in the plan; the owner approved the download). `frontend/src/data/cities.json` holds the 4,574 cities of 15,000 people or more in the United States, Canada and Mexico, built by `scripts/build_cities.py` from GeoNames' `cities15000.zip` and `admin1CodesASCII.txt` (CC BY 4.0, credited on the page and in the README). The two downloads are not in the repository.
- **Place-search answers may be cached.** A `200` with places carries `Cache-Control: public, max-age=3600, s-maxage=86400`, so the hosting provider's cache answers a text it has seen for a day. The server's own cache stays at the plan's 600 s.
- **A plan is no longer "nothing until everything".** The routes are shown before their weather is read. A plan is still whole or not shown: if the weather fails, the routes are taken off again and the error is shown.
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

## Interface redesign and clean-up (2026-12-09)
Asked for by the owner, not by the plan. What was done, and what changed for anyone reading the plan:

- **Design.** The interface was rebuilt on one direction the owner picked from three previews: white paper, black ink, square corners, one typeface (Encode Sans) in three widths, and no accent colour. The five risk levels are the only hues. `PRODUCT.md` says who the app is for, `DESIGN.md` records the design system, and `.impeccable/surfaces/` holds the chosen direction.
- **Route strips replace the route cards.** Each route is a strip on one shared mile scale, coloured by level in travel order, so the strips show where a bad stretch falls. A route that is not selected shows drive time, distance and its strip; the selected one adds arrival, average risk and the miles at each level. Moving the pointer or a finger along the selected strip reads out the checkpoint underneath; a click or tap opens it on the map. The numbers come from the API as before: nothing is computed from thresholds in the frontend.
- **Map.** Every route is an ink-cased line (one new layer, `routes-unselected-casing`). Line and checkpoint sizes scale with zoom. ETA labels sit below an east-west stretch and beside a north-south one (two label layers). Each end of the selected route is labelled with the place and time (`place-labels`). All of it still goes through `MapController`.
- **Phone.** Before the first plan the sheet is as tall as the form, so "Plan trip" is on screen without scrolling. Controls are 44 px under a coarse pointer.
- **Two independent reviews.** A design reviewer checked the build against the chosen direction three times. Its last verdict left two things open: a route badge could cover a time label on a phone, which was fixed afterwards (`badge-keepouts`) and not sent back for another review, and the font delivery below. A code reviewer listed 23 places of duplicated or dead backend code; all are applied.
- **Backend clean-up.** One table of error codes with status and message (`errors.ERRORS`); `PlannerError(code)` for every error, so `RouteTooLongError`, the last of the plan's per-code subclasses, is gone. Rules that were written twice have one home. Unreachable branches are deleted. Silent fallbacks now log a warning (never a URL or a key).
- **Behaviour that changed in the API**, each with a test: it answers in JSON whatever the `Accept` header or `?format=` says (before, those two answered 500); when the relay fails, Open-Meteo is asked directly once, and a 429 from it is reported as `weather_rate_limited` with its wait.
- **The font is served by the site** (done later the same day at the owner's word): two WOFF2 files and the font's licence in `frontend/src/assets/fonts/`. Nothing is fetched from Google Fonts.

## The wait for a plan (2026-12-09)
Asked for by the owner: "it takes a lot of time and the website freezes for sometime".

**What was measured first.**
- The page did not freeze. With the plan replayed locally, the main thread had no long task during the wait at normal speed or slowed four times; slowed six times on a phone-sized screen it had three tasks of 87 to 112 ms when the plan arrived. What the driver saw was one line of text and a disabled button for 5 to 9 seconds.
- TomTom is most of the wait. `check_providers.py --route-timing`, from this machine: Chicago to Denver, 4.0 s to the first byte with two alternatives and 1.5 s with none; New York to Los Angeles, 5.0 s and 1.6 s. Asking for alternatives costs 2.5 to 3.4 s, and the app needs them. The answers are 1.8 MB and 5.1 MB of JSON.
- Our own computing was 0.6 to 0.7 s for Chicago to Denver on the host and 2.0 s for New York to Los Angeles.
- A plan repeated on the host took 1.2 s: the route cache holds between requests there.

**What was done.**
- **Less computing, same results** (7429f77). A route's distances are measured in one pass and once per route (TomTom parsing and sampling each did it before). Heatmap cell sizes that a trip's length alone shows to be too small are passed over without counting their cells. Tests assert that the distances and the grid are exactly what they were. Three 3,000-mile routes of 40,000 points: 400 ms before, 190 ms now, on this machine.
- **Routes found ahead of the plan.** Once both places are chosen and the form has rested for 0.8 s, the page calls `POST /api/plan/prepare`, which puts the trip's routes in the route cache (kept 10 minutes, keyed by the two places, the departure hour and the weight, as before). The plan that follows starts from them. A plan pressed while that request is in flight waits for it, for at most 20 s, instead of asking TomTom a second time. It is asked again only when a place, the load or the departure hour changes.
- **The plan as a stream.** The page asks for the plan as two lines of JSON. The first is sent as soon as TomTom has answered and holds each route's line, distance and drive time; the second is the plan, or the usual error envelope. Django's gzip middleware holds a short line back until more data follows, so the view compresses the stream itself, line by line.
- **The wait, on screen.** The panel names the step in hand ("Finding truck routes", then "Reading the forecast at N checkpoints"), counts the seconds that have passed, and says so when a step is slower than usual (12 s for routes, 8 s for the forecast). The two places are pinned on the map as they are picked. When the routes are found they are drawn as empty outlines on the map and as empty strips at their real lengths in the panel, the forecast slider and the heat ramp take their places, and the camera is set once. The plan then colours everything in. Nothing shown is an estimate of progress.
- **Hashed files are cached.** Everything under `/assets` was served with `max-age=0` and checked again on every visit. It is now `immutable` for a year (`frontend/vercel.json`).
- **Not done, on purpose.** HTTP connections to the providers are not kept open between requests: it would save about 0.1 to 0.2 s, and a connection kept by a frozen serverless instance can be dead when it thaws, which would fail a plan. TomTom is not asked for three single routes in parallel instead of two alternatives: it would take 1.5 s instead of 4 to 5, but the single-route variants often coincide, so there would often be fewer than three routes to compare.

**What it costs.** Finding routes ahead spends one TomTom request each time the places, the load or the departure hour change after both places were chosen, whether or not a plan follows. TomTom's free tier allows 2,500 a day. It relies on the in-memory route cache, so a plan that lands on another serverless instance takes the full time, as before.

**Design review.** An independent design reviewer checked the wait against the direction and `DESIGN.md` and asked for five fixes; all are applied (193d854): the status region now exists before it has anything to say and includes the detail line, the duration hint comes from a named constant and the measurements below, the panel goes to the wait when the routes are found so the plan takes its place without a jump, routes found are drawn as an outline at the widths the plan uses, and `DESIGN.md` was brought up to date. The fixes were checked by screenshots and tests, not by a second review.

## Place search (2026-12-09)
Asked for by the owner: "the locations don't show up fast or doesn't show relevant/closer words to what i type".

**What was measured first, on the hosted site.** A search the server had not seen took 2.0 to 2.7 s, nearly all of it Photon, and a blank "Searching…" replaced the list at every keystroke. Photon has no idea of a town's size and matches loosely: "chic" gave Chico twice before Chicago; "los an" gave a stadium, an airport and a river; "dal" gave five counties written as if they were towns. `check_providers.py --suggest` prints what Photon and TomTom answer for the same half-typed names.

**What was done.**
- **Cities are found in the page.** The city list is searched in the browser at each keystroke, from the second letter: the largest city that begins with the text first, then cities with a later word that does ("york" finds New York City after York). Accents and punctuation need not be typed, "st", "ft" and "mt" match their full words, and a state after the name, written out or as its postal code, tells cities of one name apart. The list is its own file (71 KB compressed), fetched after the page.
- **The server is asked only for what the list does not hold**, when the cities do not fill the six suggestions: after a 250 ms pause when no city fits the text, and after 700 ms when some do. Its places follow the cities, a text is asked for once, and while an answer is on its way the last one stays on screen as far as it still holds the text.
- **On the server**, TomTom's search-as-you-type first and Photon behind it; countries, states and counties are dropped from both, and rivers and bays from Photon; Photon's places that begin with the typed text come first.
- **A row** sets the place's name apart from where it is, and "Searching…" sits under the places already found.
- **"Plan trip" with typed text that was not picked** takes the largest city that fits, without a request.

**What it costs.** Typing a city of 15,000 people or more costs nothing. Every other search is one TomTom request from the 2,500 a day that routing also uses; an address typed slowly can use three or four. If TomTom refuses, Photon answers, slowly.

**Not covered.** Named sites that are neither a town nor an address (a port, a warehouse by name) are not searched: the field says "City or address". Towns under 15,000 people are found by the server, not the list, so they appear after a pause.

## The map's ground (2026-12-09)
Asked for by the owner: "can you make map look like earth? even softly".

- The base map (OpenFreeMap's Positron style) was grey. Its style already declares Natural Earth's shaded relief as a source and draws nothing with it. `MapController` now adds one raster layer from that source directly above the background, recolours the base map's water a soft blue and lets its grey land fills through at 20 to 25%. No new provider, no key, and nothing when the fallback or the test style is in use.
- Three strengths were built and shown to the owner beside the grey map, on one Chicago to Denver plan. The owner chose the fullest: 85% up to zoom 6, fading to 45% by zoom 11 because the picture has no detail past zoom 6.
- **What it costs.** The pale green of a calm forecast in the heatmap is harder to tell from green country than it was from grey. The owner was told before choosing. Routes keep their ink casing and labels their paper halo.
- **Checks.** Forecast playback with the layer in place, 12 s on a real GPU at 1440×900 and 390×844: 721 frames each, mean 16.7 ms, worst 16.8 ms, none over 33 ms, no long tasks. 202 unit tests and 51 mocked browser tests pass. `npm run e2e:live` passes on the hosted site and now also checks that the land is drawn; `npm run e2e:docs` retook the seven screenshots.
- A preview page with four more colourful looks for the whole interface (Cab Door, Cab Stripes, Night Run, Strip Map in colour) was shown the same day. The owner did not take one of them and asked instead for the map's ground and then for the panel alone: see the next section.

## The panel in two tones (2026-12-09)
Asked for by the owner: "currently it's all white background and black text. can i get different minimalistic designs for just the left panel, it should complement the rest of the website including the earth map".

- Four treatments were rendered on the real site beside the earth map, before and after a plan, and shown on one sheet with the white panel: chart paper (warm cream), open water (pale blue with navy), night panel (dark throughout) and two-tone. The owner first chose the night panel and then, before it was built, two-tone.
- **What two-tone is.** The panel is chart paper, the warm cream of a printed map's margin. The product name and the trip form sit on a dark block that runs to the panel's edges. The answer (the wait, the recommendation, the strips, the table, any error) is read on the cream. On a phone the sheet's handle shares the dark ground.
- **How it is built.** Two sets of the same six colour roles, `--chart-*` and `--night-*` in `index.css`. `.panel` maps the chart set onto `--paper`, `--ink`, `--ink-2`, `--ink-3`, `--ground` and `--rule-soft`; `.ask` and `.sheet-handle` map the night set onto them. No other rule changed, so borders, selection by inversion, focus rings, field errors and the wait follow whichever ground they are on. `.ask` is one new wrapper in `App.tsx`. The 4px rule under the product name is gone.
- **What did not change.** Everything that floats over the map (key, forecast slider, route badges, popup) is still white paper and black ink, and the five level colours are the same everywhere.
- **Checks.** Looked at on the built site at 1440×900 and 390×844: empty form, field errors, place suggestions, both steps of the wait, the results, a server error. 202 unit tests and 51 mocked browser tests pass. `npm run e2e:live` passes on the hosted site and `npm run e2e:docs` retook the seven screenshots. `DESIGN.md` was brought up to date by the documenter.

## Blocked
- Nothing. (For about an hour from 03:00 UTC on 2026-12-09 this machine could not connect to TomTom, Open-Meteo, Photon, Vercel or GitHub, while Cloudflare-hosted services answered. The earlier ~18 s stalls to Vercel were the same network.)

## Needs the user
- The Vercel and Cloudflare tokens in `.env` are both named `truck-routing-deploy` and expire on 2027-01-08. Create new ones to deploy after that.
- Record the optional walkthrough video from the script in `docs/WALKTHROUGH.md`.
- Finding routes ahead of the plan stays on (the owner's word, 2026-12-09).
- Place search on the server stays TomTom first, Photon second (the owner's word, 2026-12-09).

## Milestone self-checks
- **M0 (real providers, 2026-12-09).** `check_providers.py`: TomTom Chicago to Denver 3 routes, 10,785 points in the first, 115 progress entries, 4.1 s. New York to Los Angeles: HTTP 200, 3 routes, 5.6 s. Photon: 200, "Chicago" in the top 3. TomTom geocode: 5 results with positions. Open-Meteo: 3 points × 7 hours, `X-RateLimit-Cost` 3.0. Basemap: 200, has glyphs, fonts Noto Sans Regular, Bold and Italic.
- **M1.** Relay check passes: `/health` 200, no key 403, 2 points with the key, `x-ratelimit-remaining` 598 (its own quota). `./scripts/deploy.sh` ran all three parts twice without error. The site returned the app and `/api/health` through the rewrite.
- **M2–M4.** 747 backend tests pass, Ruff is clean. They cover every row of the M2.3 threshold table, the load rules at 30,000/30,001 and 40,000/40,001 lb, checkpoints and ETAs, scoring, the ten recommendation cases, severity, the corridor grid, the three clients against mocked HTTP, both services, every validation rule and every error code. Outside the suite, 107 boundary cases and 3,951 tie cases were checked by script.
- **M4.4, real providers, local server, after the backend rework.**
  - Chicago to Denver at 25 miles: 7.0 s (TomTom 6.0 s, weather 0.7 s, our computing 0.2 s), 33 KB gzipped, heatmap 366 cells of 50 km in 1.7 s. Repeated: 0.2 s from cache.
  - Chicago to Denver at 10 miles: sampled every 10 miles, 355 checkpoints.
  - New York to Los Angeles at 10 miles: stepped up to 25, 8.0 s (our computing 0.5 s), 75 KB gzipped. Target of 30 s met.
  - Chicago to Honolulu: `no_route_found`.
  - Three checkpoints checked by hand against the brief: gust 59.1 mph is No Travel for any load; gust 47.0 mph at 42,000 lb is No Travel (L2); gust 42.3 mph at 42,000 lb is Severe (L3).
- **M5–M7.** `npm run lint` (Oxlint and Prettier, no warnings), `typecheck`, 124 unit tests, the build, and 48 mocked browser tests pass. MapLibre is in its own chunk (1,029 KB, 273 KB gzipped). After the redesign the screens were inspected at 1440×900 and at 390×844 as a touch device, with a real Chicago to Denver plan: empty form, results, strip read-out, checkpoint popup, place suggestions, field errors, loading, a provider error, and the three recommendation outcomes.
- **M6.3 performance, measured again after the redesign.** The forecast was played for 12 s on a real GPU (Apple M1, Metal), with the real base map and a real Chicago to Denver plan, at 1440×900 and at 390×844: 721 frames each, mean 16.7 ms, 95th percentile 16.7 ms, worst 16.8 ms, no frame over 33 ms, no long tasks. Before the redesign a sweep of the slider measured mean 16.6 ms and worst 17.6 ms.
- **M7.2.** Three 3,000-mile routes of 40,000 points are planned with under 1.5 s of our own computing (asserted in `test_plan_trip.py`).
- **Hosted site (M8.1), final deployment (after the redesign and clean-up).** `check_live.py https://truck-weather-routing-two.vercel.app` passes:
  - Chicago to Denver at 25 miles: 5.3 s (TomTom 3.4 s, weather 0.2 s, our computing 0.7 s), 32 KB gzipped, heatmap 128 cells of 103 km in 0.9 s. The first deployment took 7 to 11 s.
  - New York to Los Angeles at 10 miles: stepped up to 25, 8.7 s (our computing 2.0 s), 73 KB gzipped. Target of 30 s met; the first deployment took 31.7 s.
  - Hand checks on the live answers: gust 52.8 mph at 42,000 lb and gust 48.1 mph at 42,000 lb are both No Travel under load rule L2.
  - `npm run e2e:live` passes, and `npm run e2e:docs` retook the six walkthrough screenshots from the hosted site. Three plans inside one minute used up the weather quota once, and the heatmap of the next plan was refused until the minute had passed; the slider showed its own Retry, as designed.
- **The wait for a plan, on the hosted site (2026-12-09, after 193d854).**
  - `check_live.py` passes, doing what the page does. Routes found ahead in 3.7 and 4.1 s; the streamed Chicago to Denver plan then took 1.3 and 1.0 s (it took 5.3 to 6.3 s before), our computing 0.3 s (0.6 to 0.7 before). The routes line reached the client 0.2 s before the plan line, which is the time the weather took: the stream is not buffered on the way, through the Vercel Python runtime and the site's rewrite.
  - New York to Los Angeles as one JSON document: 7.7 s with TomTom at 4.9 s, and 12.2 s on a run where TomTom took 9.7 s. Our computing 1.0 to 1.1 s (2.0 before).
  - In a real browser on the hosted site, real GPU, 1440×900. "Plan trip" pressed 5 s after choosing the destination, Chicago to Denver, twice: the wait on screen in 0.04 s, routes on the map at 0.99 and 0.86 s, the plan at 1.15 and 1.05 s, the heatmap at 1.74 and 1.63 s. Pressed at once, Dallas to Atlanta: routes at 3.21 s, the plan at 3.40 s, the heatmap at 3.94 s. No long task and no frame over 50 ms in any of the three.
  - One earlier run of that browser measurement did not reach the heatmap within its 90 s limit. It had no request log, so the cause is not known; the weather quota is the likeliest, because the live check and the live browser test had run in the minutes before. The three runs above were made after it with a request log, and were clean.
  - Forecast playback measured again with the final build (12 s, real GPU, 1440×900 and 390×844): 721 frames each, mean 16.7 ms, worst 16.8 ms, none over 33 ms, no long tasks.
  - `npm run e2e:live` passes in 8 s. `npm run e2e:docs` retook the six screenshots and added `07-waiting.png`.
  - The font and the other hashed files answer with `cache-control: public, max-age=31536000, immutable`; the page makes no request to Google.
  - 790 backend tests, 124 unit tests and 48 mocked browser tests pass.
- **Place search, on the hosted site (2026-12-09, after 910ca41).**
  - In a real browser: typing "chicag" one key at a time, the list was on screen with Chicago first 9 to 18 ms after each key, and no search was sent to the server. On the local build the list followed a keystroke in 6 to 7 ms at desktop and phone sizes.
  - Typing "1600 pennsylvania ave nw" at 60 ms a key: one search sent, and the White House offered 2.4 s after the first key, which is about a second after the last.
  - Searches the server had not seen: 0.37 to 0.77 s for five texts ("marfa" leads with Marfa, TX; "denver ia" with Denver, IA), against 2.0 to 2.7 s before and about 4 s while Photon was slow. The same text again: 0.03 to 0.11 s, answered by the host's cache (`x-vercel-cache: HIT`).
  - `check_live.py` passes with its address search added. `npm run e2e:live` passes.
  - 811 backend tests, 199 unit tests and 51 mocked browser tests pass.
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
