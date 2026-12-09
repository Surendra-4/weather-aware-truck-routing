# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

A truck driver planning their own trip before setting off. They are parked at a depot or a truck stop, on a phone or a laptop, and have a few minutes to decide which way to go and whether to go at all. (Confirmed by the owner on 2026-12-09.)

A second audience is the person reviewing the assignment this project answers. They open the hosted site on a desktop and judge it against `ASSIGNMENT.md`, where "UI, map & heatmap smoothness and performance" carries 40% of the score.

## Product Purpose

The driver enters an origin, a destination, a departure time, the load weight and how often to sample the weather (every 10, 25 or 50 miles). The product returns up to three truck routes, the forecast at each checkpoint for the hour the truck will be there, a risk level for every stretch, and one recommended route. A heatmap shows how the weather risk along the corridor changes over the next 48 hours.

Success is a driver who can answer two questions in under a minute: which route, and is it safe to leave now.

## Positioning

The forecast is read at the truck's own arrival time for each point on each route, and the risk rules change with the load: a light trailer is stopped by wind that a heavy one can drive through. A weather map shows what is happening now; this shows what the truck will meet.

## Operating Context

- One screen: a trip form, the result (recommendation, route comparison, checkpoint table) and a map with the routes, the checkpoints, a legend and the forecast slider.
- Used on a phone held in the hand and on a laptop or desktop. Both must work; the driver's phone comes first.
- Routes come from TomTom, place suggestions from Photon, weather from Open-Meteo, the base map from OpenFreeMap. All are free tiers with rate limits.
- Units are miles, mph, pounds and inches per hour. Times are shown in the driver's local time zone.

## Capabilities and Constraints

- Five risk levels, always named and ordered the same way: Low, Moderate, High, Severe, No Travel. Colour never carries a level on its own; the name is always shown with it.
- The recommendation prefers the fewest No Travel miles, then Severe, then High, then the lowest average risk, then the shortest drive.
- ETAs assume continuous driving with no rest breaks. The interface says so.
- All thresholds and the recommendation live in the backend. The frontend displays what the API returns and never recomputes risk.
- Map updates go through `frontend/src/map/MapController.ts`, never through React state. The slider must stay smooth while it plays.
- User-facing error text is written once, in the backend.
- No accounts, no saved trips, no database.

## Brand Commitments

- The name on screen and in the browser tab is "Weather-Aware Truck Routing".
- There is no logo and no existing brand identity to preserve.
- Plain, direct wording. The interface states what it found and what it assumed.

## Evidence on Hand

- Real routes and forecasts from the live providers; hand-made fixtures in `frontend/e2e/fixtures/` for tests.
- Screenshots of the current interface in `docs/screenshots/`.
- There are no customers, testimonials, benchmarks or prices, and none may be invented.

## Product Principles

1. The answer first: the recommended route and whether travel is advised are readable before anything else.
2. Show the evidence: every level can be traced to the wind, gust, rain or snow value and the rule that set it.
3. The map is the workspace. Panels sit beside or over it and never make it stutter.
4. Say what was assumed: sampling changes, departure changes and the no-rest-breaks assumption are stated in plain words.

## Accessibility & Inclusion

- Keyboard access to every control, visible focus, and labelled form fields.
- Risk levels are distinguishable without colour: each has its name next to its colour.
- Motion respects `prefers-reduced-motion`.
