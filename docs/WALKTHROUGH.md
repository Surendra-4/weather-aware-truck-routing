# Walkthrough

Three parts: a guided tour of the app, a tour of the code, and a script for a three-minute demo.

The screenshots are taken from the hosted site with real TomTom routes and real Open-Meteo weather by `npm run e2e:docs`, so they show whatever the weather was on the day they were last taken.

## Guided tour

### 1. Enter the trip

The driver enters an origin, a destination, a departure time, the load weight and how often to sample the weather.

- Typing two letters in a place field brings up cities at once, the largest first: "chi" leads with Chicago. They come from a list the page holds, so nothing is waited for. Accents need not be typed, "st" and "saint" are the same, and a state after the name ("springfield mo") tells two cities apart.
- An address or a small town is searched on the server after a short pause in typing, and listed under any cities.
- Suggestions can be chosen with the mouse or with the arrow keys and Enter.
- Text that is typed but not picked is resolved to its first suggestion when the form is submitted.
- The departure defaults to the next quarter hour and can be up to 10 days ahead.

- Each place is pinned on the map as it is picked, and the map goes to it.

![The trip form beside the empty map](screenshots/01-form.png)

### 2. Wait for the plan

Finding three truck routes takes the routing service 3 to 5 seconds, and nothing can be shown before it answers. The page does two things about that.

- **It starts early.** As soon as both places are chosen it asks the server to find the routes. By the time "Plan trip" is pressed most of the wait is usually over, and the plan arrives in about a second.
- **It shows what is happening.** The panel names the step in hand, "Finding truck routes" and then "Reading the forecast at N checkpoints", and counts the seconds that have passed. The moment the routes are found they are drawn on the map in ink, and listed at their real lengths with empty strips. The plan then colours them in. Nothing shown is an estimate of progress.

![The wait: both places pinned, the first step in hand](screenshots/07-waiting.png)

### 3. Read the recommendation

"Plan trip" returns three truck routes. The block at the top of the result names the recommended route and lists the criteria that decided it, with every route's value, so the choice can be checked. It is drawn open when the route is clear, boxed when the route carries High or Severe miles, and white on black when travel is not advised.

Under it each route is a strip on one shared mile scale, coloured by risk level in travel order. The strips show where a bad stretch falls and how the routes compare in length, not only how many miles are at each level. The selected route also gives its arrival time, its average risk and the miles at each level.

The map's ground is the land in its natural colours. On it each route is coloured by risk level along its length, inside a black outline so it stands clear of the country it crosses. The selected route is drawn wider, with its checkpoints and their ETAs. A badge on each route gives its letter, travel time and distance.

![Three routes coloured by risk level, with the recommendation and the route strips](screenshots/02-results.png)

### 4. Check a checkpoint against the rules

Select a route by clicking its strip, its line on the map or its badge. The table under the strips lists every checkpoint of that route with its ETA, wind and gust, rain, snow and level.

Moving the pointer along the selected route's strip reads out the checkpoint underneath: mile, ETA, level, wind and gust. A click there opens that checkpoint on the map.

Clicking a row, or a checkpoint on the map, opens a popup with the same raw values, the level, and which factor set it. When a load rule raised the level, the popup and the table say which rule. This is how any classification can be checked against the brief's table by eye.

![A checkpoint popup with its raw weather values, its level and what set it](screenshots/03-checkpoint.png)

### 5. Move through the forecast

The slider over the map moves the heatmap from the departure hour to 48 hours later, and "Play forecast" animates it. The heatmap shows a continuous severity built from the same thresholds as the levels, drawn under the routes and under the place names. "Show heatmap" switches it off.

![The heatmap at the departure hour](screenshots/04-heatmap-hour-0.png)

![The heatmap 24 hours later](screenshots/05-heatmap-hour-24.png)

### 6. On a phone

Under 1024 px wide the panel becomes a sheet under the map. It scrolls inside itself and folds away with the handle at its top, so the map and the forecast slider stay on screen together.

![The same plan on a phone-sized screen](screenshots/06-phone.png)

### When something goes wrong

- A provider that is down or busy is named in plain words, written once on the server. "Retry" sends the same trip again without retyping.
- When a provider says how long to wait, the page counts down and tries once by itself.
- A field the server rejects is marked with the server's message.
- If only the heatmap fails, the routes stay on screen and the slider offers its own Retry.
- If the weather cannot be read after the routes were found, the routes are taken off again and the error is shown: a plan is whole or it is not shown.
- If the routing service is slow, the wait says so after 12 seconds.

## Code tour

All paths are from the repository root.

| Rule or feature | Where it lives |
| --- | --- |
| Wind, rain and snow thresholds; the three load rules | `backend/planner/domain/risk.py`, `classify_weather` |
| Heatmap severity from the same thresholds | `backend/planner/domain/risk.py`, `heatmap_severity` |
| Where checkpoints go; which sampling interval a plan uses | `backend/planner/domain/checkpoints.py`, `checkpoint_miles`, `choose_interval` |
| ETA at a checkpoint; which forecast hour it reads | `backend/planner/domain/checkpoints.py`, `eta_offset_s`, `round_up_hour` |
| Miles at each level, average risk, coloured map segments | `backend/planner/domain/scoring.py` |
| The recommendation, its reasons and its headline | `backend/planner/domain/recommend.py` |
| The corridor grid for the heatmap | `backend/planner/domain/corridor.py` |
| Every limit and fixed number | `backend/planner/domain/constants.py` |
| One plan from start to finish, in its two steps | `backend/planner/services/plan_trip.py`, `find_routes`, `finish_plan` |
| The plan as a stream; finding routes ahead of it | `backend/planner/views.py`, `PlanView`, `PrepareView` |
| TomTom routes, fallbacks and place search; Photon; Open-Meteo and the relay | `backend/planner/clients/` |
| Which place search answers | `backend/planner/services/geocode.py` |
| The city list and how it is searched | `frontend/src/data/cities.json` (built by `scripts/build_cities.py`), `frontend/src/lib/cities.ts` |
| Cities first, then the server; when the server is asked | `frontend/src/hooks/useLocationSuggest.ts` |
| Input validation and the JSON the API returns | `backend/planner/serializers.py` |
| The error format and every user-facing error message | `backend/planner/exceptions.py`, `backend/planner/errors.py` |
| The weather relay | `relay/src/index.js` |
| Everything drawn on the map | `frontend/src/map/MapController.ts` and the layer files beside it |
| The land under the map | `frontend/src/map/earthLayer.ts` |
| Blending the heatmap between forecast hours | `frontend/src/map/heatmapFrames.ts` |
| The plan request, its retry and countdown; asking for routes ahead | `frontend/src/hooks/useTripPlan.ts` |
| Reading the plan stream | `frontend/src/api/client.ts`, `planTrip` |
| The wait: its steps, seconds and the routes found | `frontend/src/components/PlanProgress.tsx`, `PendingRoutes` in `RouteList.tsx` |
| The form and the place field | `frontend/src/components/TripForm.tsx`, `LocationInput.tsx` |

The domain package imports nothing from Django or `requests`, so every rule above can be read and tested on its own. The tests for each file are in `backend/planner/tests/` under the same name.

## Three-minute demo script

1. **The question (20 s).** "A driver has a load and a departure time and wants the safest way there." Show the empty form and the map.
2. **Enter the trip (30 s).** Type "Chicago" and pick it with the arrow keys: the map goes there. Type "Denver". Set the load to 42,000 lb, leave 25 miles, press "Plan trip". Point at the routes arriving in ink before their colours.
3. **The recommendation (40 s).** Read the recommendation: which route, and the line that decided it. Point at the three strips: where each route's bad stretch falls on the mile scale, then time, distance, miles at each level and average risk.
4. **The map (30 s).** Point at the colours along each route and the ETAs beside the checkpoints. Click another route's badge to select it. Move the pointer along the selected strip and click a red stretch to open that checkpoint.
5. **One checkpoint, checked by hand (40 s).** Click a windy row in the table. Read wind and gust from the popup, find the gust in the brief's table, and show that the level matches. If a load rule applied, say which.
6. **The forecast (30 s).** Press "Play forecast" and let the heatmap run. Pause, then drag the slider to 24 hours.
7. **On a phone (20 s).** Narrow the window. Fold the sheet away and bring it back.
