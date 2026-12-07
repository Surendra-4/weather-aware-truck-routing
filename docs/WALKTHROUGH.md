# Walkthrough

This walkthrough describes the user journey and the files that implement each step. The screenshot capture test is intended to run against the deployed URL once deployment credentials are available. It saves the empty form, a real trip, an open checkpoint, heatmap hours 0 and 24, and the narrow-screen view under `docs/screenshots/`.

## Guided tour

1. Open the app and enter an origin, destination, departure time, cargo weight, and sampling interval. Location suggestions are debounced and keyboard accessible.
2. Submit the trip. The recommendation banner explains the deciding risk and time criteria. Route cards show distance, travel time, recommendation status, and worst risk.
3. Select a route card. The checkpoint table updates to show each mile, ETA, wind, gust, rain, snow, and risk level. Selecting a row opens the checkpoint details on the map.
4. Use the forecast slider to move from departure through 48 hours. The heatmap severity updates along the corridor while the route and checkpoint layers remain visible.
5. On a narrow screen, the map and results become a scrollable sheet. The same form controls and keyboard interactions remain available.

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
- Map state is kept by `frontend/src/map/MapController.ts`.
- Forecast state and labels live in `frontend/src/hooks/useHeatmap.ts`, `map/heatmapFrames.ts`, and `components/ForecastSlider.tsx`.

## Three-minute demo script

- Start on the empty form and say that the driver chooses a route using weather, load, and travel time.
- Enter Chicago and Denver, choose a departure time, set the load to 42,000 lb, and leave the interval at 25 miles.
- Submit and point to the recommendation banner, then compare the three route cards.
- Select route B and open a checkpoint row. Read the ETA and raw weather values before naming its risk level.
- Move the slider to 24 hours and explain that the heatmap shows continuous severity from the same weather thresholds.
- Resize to a narrow viewport and show that the form, route cards, table, and slider remain usable.
