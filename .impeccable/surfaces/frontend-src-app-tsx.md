---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: []
---

# Surface brief: the trip planner screen

Scope: the single screen of the app (`frontend/src/App.tsx` and everything it renders). Visitor mode: Operate.

Audience and job: a truck driver, parked, on a phone or laptop, deciding which route to take and whether to leave now. Primary action: "Plan trip". Content: the server's recommendation, three routes, every checkpoint's forecast, the 48-hour corridor heatmap. Constraints: all behaviour, accessibility and test hooks stay; map updates go through `MapController`; no thresholds in the frontend.

## Direction contract

THESIS: A route is a line, so it is drawn as one. The three routes are straightened onto one mile scale, in travel order, so the driver sees where the bad stretch falls and how long each road is at a glance. It refuses the category default of three look-alike summary cards whose by-level bar hides where the risk is.

OWN-WORLD: White paper (#FFFFFF), map ink (#111111), ground tint (#F3F3F1) and secondary ink (#444444). There is no accent colour: the only hues on screen are the five risk levels, and they appear only as data. Encode Sans in three widths: Expanded for the product name and the recommendation, normal for reading, Condensed for labels and table figures, with tabular numerals. Square corners everywhere. 4px rules open sections, 1.5px lines bound controls, 1px lines separate rows. Level swatches are squares, as on a map key. Selection is inversion (ink ground, white type), never a colour.

STORY: The driver learns which route is recommended and whether travel is advised, sees on the strips where each route's risk sits, checks the evidence in the checkpoint table and on the map, and scrubs the 48-hour forecast to judge when to leave.

FIRST VIEWPORT: Desktop 1440x900: a 450px white panel on the left, closed by a 2px ink rule; the map fills the rest. Panel, top to bottom: product name over a 4px rule; the trip form (origin, destination, departure beside load, the interval control beside the black "Plan trip" button, the primary action). After a plan the panel scrolls to the result: the recommendation (route letter in a 56px inverse square beside the server's headline), the notices, three route strips over a shared mile ruler (selected strip 16px tall, the others 7px), then the checkpoint table. Over the map: legend top right, forecast slider bottom centre, a badge on each route line. Phone 390x844: the map on top with legend and slider, the panel a sheet beneath it.

FORM: Strip Map, position 1 of 7 on the ordered list; seed:8d7a82d3f691e0c4. The roll assigned position 4 (Guide Sign); the owner picked this card on the decision page. Signature interaction: moving along the selected route's strip reads out the checkpoint under the pointer (mile, ETA, level) and a click opens it on the map. Motion grammar: nothing moves unless the data changed. A strip changes height when its route is selected, the section rule sweeps while a plan loads, and the slider drives the heatmap. All of it stops under reduced motion.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved

- None.
