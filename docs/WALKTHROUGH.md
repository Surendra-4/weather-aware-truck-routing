# Walkthrough

This walkthrough describes the user journey and the files that implement each step. The screenshots were taken from the production build with real TomTom routes and real Open-Meteo weather for Chicago to Denver on 9 December 2026.

## Guided tour

1. Open the app and enter an origin, destination, departure time, cargo weight, and sampling interval. Type at least three letters in a place field and pick a suggestion.

   ![The trip form beside the empty map](screenshots/01-form.png)

2. Submit the trip. The recommendation banner names the recommended route and lists the criteria that decided it. Route cards show distance, travel time and worst risk level. On the map each route is coloured by risk level along its length, the selected route is drawn wider with its checkpoints and their ETAs, and a badge on each route gives its letter, travel time and distance.

   ![Three routes coloured by risk level with the recommendation and route cards](screenshots/02-results.png)

3. Select a route by clicking its card, its line on the map, or its badge. The checkpoint table follows the selection. Click a table row or a checkpoint on the map to open its popup: mile, ETA, wind, gust, rain, snow, the level, and which factor set it. When a load rule raised the level the popup says so, as here, where a 39 mph gust is Severe for a 42,000 lb load.

   ![A checkpoint popup showing gust 39.1 mph, Severe, set by wind under load rule L3](screenshots/03-checkpoint.png)

4. Move the forecast slider from departure through 48 hours, or press "Play forecast". The heatmap shows severity along the corridor for that hour, drawn under the routes and under the basemap's place names. "Show heatmap" switches it off.

   ![The heatmap 18 hours after departure](screenshots/04-heatmap-hour-18.png)

5. On a narrow screen the map sits above the results and the route badges shrink to their letters.

   ![The same plan on a phone-sized screen](screenshots/05-phone.png)

## Code tour

- Risk thresholds and load rules live in `backend/planner/domain/risk.py` and `constants.py`.
- Checkpoint miles, ETA interpolation, interval adjustment, and the 96-hour limit live in `backend/planner/domain/checkpoints.py`.
- Stretch-weighted miles, average risk, route segments, and maxima live in `backend/planner/domain/scoring.py`.
- Route ranking, tie tolerance, reasons, status, and headlines live in `backend/planner/domain/recommend.py`.
- Heatmap severity and the corridor grid live in `backend/planner/domain/risk.py` and `corridor.py`.
- TomTom routing, Photon suggestions, and Open-Meteo fetching live in `backend/planner/clients/`.
- Plan orchestration and heatmap orchestration live in `backend/planner/services/plan_trip.py` and `heatmap.py`.
- Validation and the documented error envelope live in `backend/planner/serializers.py`, `views.py`, and `exceptions.py`.
- API models and request handling live in `frontend/src/api/`.
- The form and location combobox live in `frontend/src/components/TripForm.tsx` and `LocationInput.tsx`.
- The map is owned by `frontend/src/map/MapController.ts`. Layer definitions live beside it in `routeLayers.ts`, `checkpointLayers.ts` and `heatmapLayer.ts`.
- The heatmap request lives in `frontend/src/hooks/useHeatmap.ts`, the blending between forecast hours in `map/heatmapFrames.ts`, and the slider in `components/ForecastSlider.tsx`.

## Three-minute demo script

- Start on the empty form and say that the driver chooses a route using weather, load, and travel time.
- Enter Chicago and Denver, choose a departure time, set the load to 42,000 lb, and leave the interval at 25 miles.
- Submit and point to the recommendation banner, then compare the three route cards.
- Select route B and open a checkpoint row. Read the ETA and raw weather values before naming its risk level.
- Move the slider to 24 hours and explain that the heatmap shows continuous severity from the same weather thresholds.
- Resize to a narrow viewport and show that the map, route cards, table, and slider remain usable.
