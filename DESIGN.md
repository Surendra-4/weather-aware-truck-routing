---
name: Weather-Aware Truck Routing
description: Truck routes drawn as strips on one mile scale, in paper, ink and five risk-level colours.
colors:
  paper: "#ffffff"
  ink: "#111111"
  ink-2: "#444444"
  ink-3: "#6b6b6b"
  ground: "#f3f3f1"
  rule-soft: "#d9d9d6"
  chart: "#f6f1e3"
  chart-ink: "#1c1a15"
  chart-ink-2: "#4b463a"
  chart-ink-3: "#6b6557"
  chart-ground: "#ebe4d1"
  chart-rule: "#d9cfb8"
  night: "#181a18"
  night-ink: "#f3f1e9"
  night-ink-2: "#bfbcb1"
  night-ink-3: "#9c998f"
  night-ground: "#262a27"
  night-rule: "#373c38"
  risk-low: "#2e9e5b"
  risk-moderate: "#f2c230"
  risk-high: "#f28c28"
  risk-severe: "#d7352b"
  risk-no-travel: "#7b2d8e"
typography:
  display:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1
    fontVariation: "'wdth' 125"
  headline:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "1.1875rem"
    fontWeight: 700
    lineHeight: 1.25
    fontVariation: "'wdth' 112"
  title:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 700
    lineHeight: 1.3
    letterSpacing: "0.04em"
    fontVariation: "'wdth' 125"
  body:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.4
    fontFeature: "'tnum'"
  body-small:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.4
  control:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 500
    lineHeight: 1.4
  figure:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.4
    fontFeature: "'tnum'"
    fontVariation: "'wdth' 78"
  note:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.4
    fontVariation: "'wdth' 78"
  label:
    fontFamily: "'Encode Sans', system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: "1rem"
    letterSpacing: "0.04em"
    fontVariation: "'wdth' 78"
rounded:
  none: "0px"
spacing:
  label-gap: "4px"
  field-gap: "12px"
  block: "20px"
  section: "24px"
  panel-pad-top: "22px"
  panel-pad-top-narrow: "16px"
  panel-inline: "26px"
  panel-inline-narrow: "18px"
components:
  button-primary:
    backgroundColor: "{colors.night-ink}"
    textColor: "{colors.night}"
    rounded: "{rounded.none}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.night-ink-2}"
    textColor: "{colors.night}"
  button-primary-disabled:
    backgroundColor: "{colors.night-ground}"
    textColor: "{colors.night-ink-2}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "7px 14px"
  button-secondary-hover:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  button-secondary-chart:
    backgroundColor: "{colors.chart}"
    textColor: "{colors.chart-ink}"
    rounded: "{rounded.none}"
    padding: "7px 14px"
  button-secondary-chart-hover:
    backgroundColor: "{colors.chart-ink}"
    textColor: "{colors.chart}"
  input-text:
    backgroundColor: "{colors.night}"
    textColor: "{colors.night-ink}"
    typography: "{typography.control}"
    rounded: "{rounded.none}"
    padding: "0 10px"
    height: "40px"
  segmented-option:
    backgroundColor: "{colors.night}"
    textColor: "{colors.night-ink}"
    rounded: "{rounded.none}"
    height: "40px"
  segmented-option-selected:
    backgroundColor: "{colors.night-ink}"
    textColor: "{colors.night}"
  suggestion-active:
    backgroundColor: "{colors.night-ink}"
    textColor: "{colors.night}"
    padding: "9px 10px"
  route-letter:
    backgroundColor: "{colors.chart}"
    textColor: "{colors.chart-ink}"
    rounded: "{rounded.none}"
    size: "22px"
  route-letter-selected:
    backgroundColor: "{colors.chart-ink}"
    textColor: "{colors.chart}"
  recommendation-letter:
    backgroundColor: "{colors.chart-ink}"
    textColor: "{colors.chart}"
    typography: "{typography.display}"
    rounded: "{rounded.none}"
    size: "56px"
  recommendation-caution:
    backgroundColor: "{colors.chart-ground}"
    textColor: "{colors.chart-ink}"
    padding: "14px"
  recommendation-no-travel:
    backgroundColor: "{colors.chart-ink}"
    textColor: "{colors.chart}"
    padding: "14px"
  tag-recommended:
    backgroundColor: "{colors.chart-ink}"
    textColor: "{colors.chart}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "2px 6px"
  level-swatch:
    rounded: "{rounded.none}"
    size: "10px"
  map-overlay:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "10px 12px"
  table-row-hover:
    backgroundColor: "{colors.chart-ground}"
---

# Design System: Weather-Aware Truck Routing

## Overview

**Creative North Star: "The Strip Map"**

A strip map straightens a road into a line and reads it from one end to the other; a road-atlas mileage chart sets every distance on one ruled grid. This system is built from those two printed objects. A route is a line, so it is drawn as one: each route becomes a strip on a shared mile scale, coloured in travel order by the weather risk the truck will meet there. Everything else on the screen is what that strip is printed on, and there are three grounds, each with its own ink. The trip is asked for on night: a dark block at the head of the panel that holds the product name and the form. The answer is read on chart paper, the warm cream of a printed map's margin. What floats on the map (key, forecast slider, route badges, popups, zoom control) is white paper with near-black ink. Under the map lies the earth in its natural colours. All of it is ruled lines and one typeface.

The screen is dense and quiet. There is no accent colour, no blurred shadow and no rounded control. Hierarchy comes from line weight (4px, 1.5px, 1px), from the width of the type (condensed, normal, expanded) and from inversion (ink ground, paper type). Hue is reserved for data: the only colours a driver sees in the interface are the five risk levels, and each one always stands beside its name.

Nothing moves unless the data changed. A strip grows when its route is selected. While a plan is being made, ink sweeps along the stretch of rule for the step in hand, the panel scrolls to the wait, and the map moves to the places picked and then to the routes found. The forecast slider drives the heatmap. All of it stops under `prefers-reduced-motion`; the wait's steps, its sentence and its count of seconds are text and stay.

**Key Characteristics:**
- Routes drawn as strips on one shared mile scale, with a ruler beneath.
- Three grounds (night for the question, chart paper for the answer, white paper over the map), each with its own ink; no accent colour.
- Five risk-level colours, used only as data, always named.
- One typeface, Encode Sans, with width used as the role.
- Square corners; depth from ruled lines, never from shadow.
- Selection is inversion, never a colour.

## Colors

Three grounds, each with the same six roles: paper, ink, second ink, third ink, ground and soft rule. The five level colours are data and belong to the product, not to the brand.

### Neutral

The three grounds:
- **Page** (`paper`, `ink`, `ink-2`, `ink-3`, `ground`, `rule-soft`): white paper and near-black ink. It is the root, so it is what everything outside the panel uses: the key, the forecast slider, route badges, popups, the zoom control and the credit over the map, and the map area behind the tiles. Map paint cannot read a stylesheet, so the page neutrals the map draws with are each written once more, in `frontend/src/map/colors.ts`, and every map layer takes them from there.
- **Chart paper** (`chart`, `chart-ink`, `chart-ink-2`, `chart-ink-3`, `chart-ground`, `chart-rule`): a warm cream with a brown-black ink. It is the panel: the wait, the strip guide, the recommendation, notices, route strips, the checkpoint table, errors and the provider credits, and the 2px line that closes the panel against the map.
- **Night** (`night`, `night-ink`, `night-ink-2`, `night-ink-3`, `night-ground`, `night-rule`): a near-black ground with light lettering. It is the block at the head of the panel where the trip is asked for (product name, lede, trip form) and the phone sheet's handle. It sets `color-scheme: dark`, so the browser's own parts of a field (the calendar mark, the number arrows) follow.

The six roles, which mean the same thing on every ground:
- **Paper** (`--paper`): the ground of the region, of every control and overlay in it, the type on inverted blocks, and the edge of the strip caret. On the map, the inside of a route line before its weather is known.
- **Ink** (`--ink`): text, every bounding line, the primary button, selected states, focus rings, the text caret and native control accents. On the map, route casings.
- **Second Ink** (`--ink-2`): labels, notes, the lede, ruler figures, column heads, the attribution line, and the ground of the primary button under a pointer.
- **Third Ink** (`--ink-3`): placeholder text and the border and text of disabled buttons. Nothing else.
- **Ground** (`--ground`): row and route hover, the caution recommendation, the disabled primary button, the backing of the heat ramp in the key, the map area behind the tiles, and the empty strip of a route that has been found but not yet weighed against the weather.
- **Soft Rule** (`--rule-soft`): the 1px lines between table rows and suggestion rows, the stretches of the wait's rule that are not yet finished, the line under the sheet handle, and the second line of text on an inverted block (the reasons on the No Travel recommendation, the place's whereabouts on the active suggestion), where second ink would not hold on an ink ground.

### Data: the five risk levels
- **Low** (`risk-low`), **Moderate** (`risk-moderate`), **High** (`risk-high`), **Severe** (`risk-severe`), **No Travel** (`risk-no-travel`). Their source is `frontend/src/lib/risk.ts`; they are set inline from that file and never written into a stylesheet. They colour strip segments, 10px key swatches, route lines and checkpoint dots on the map, and the heatmap, where the same five run as one ramp with rising opacity (0 to 0.85). The ramp's stops are computed from the five level colours, so the heatmap and its key cannot drift from the levels.

### Named Rules
**The Region Rule.** A component never names a ground. It is written in `--paper`, `--ink`, `--ink-2`, `--ink-3`, `--ground` and `--rule-soft`, and the region it sits in decides what those are: the root gives the page's, `.panel` maps chart paper onto the six names, and `.ask` and `.sheet-handle` map night onto them. Those are the only rules that mention `--chart-*` or `--night-*`. A component moved from one region to another needs no change.

**The Data-Only Hue Rule.** A hue on this screen means a risk level and nothing else. Buttons, links, focus, errors, hover and selection are drawn in ink or one of the named neutrals; no stylesheet carries a neutral that is not a token. The cream of chart paper and the near-black of night are grounds and mean nothing. The base map's own cartographic colours are the one thing outside this rule; they belong to the map provider. So does the land itself: the map draws the earth in its natural colours (green plains, tan high country, blue water), and those greens are country, not a level. A level on the map is always a line in an ink casing, a ringed dot, or the heatmap that the key names.

**The Named Level Rule.** A level colour never appears in the interface without its name beside it or in the key above it. Every swatch carries a 1px outline in the ink of its region, as on a map key, so Moderate yellow holds on white and on cream.

**The Inversion Rule.** Selected, active and most-severe states swap ground and type: the region's ink as ground, the region's paper as type. On chart paper and on the map's overlays that is a dark block with light type. On night, where ink is light, it is a light block with dark type. This covers the selected interval, the active suggestion, the selected route letter, the Recommended tag, the No Travel recommendation and text selection.

## Typography

**Typeface:** Encode Sans (with system-ui, sans-serif), one variable font: width 75 to 125, weight 400 to 700. The site serves it itself, from `frontend/src/assets/fonts/` through two `@font-face` rules in `frontend/src/index.css`: a Latin file, preloaded in `frontend/index.html`, and an extended-Latin file that is fetched only when a place name needs one of its letters. Both swap in over the fallback. No font is loaded from another host. The page has no second face. Text drawn inside the map itself (checkpoint ETAs and the place labels at a route's ends) is set in the base map's own font, because a map can only draw with the fonts its style serves; see Components, Map drawing.

**Character:** A highway-sign grotesque that changes width instead of changing family. Condensed sets figures and labels tight, like a mileage chart; expanded sets the two things that must be read first.

### Hierarchy
- **Display** (700, 2rem, line-height 1, width 125%): the recommended route's letter in its 56px inverse square. One per screen.
- **Headline** (700, 1.1875rem, line-height 1.25, width 112%, balanced wrap): the recommendation headline from the server.
- **Title** (700, 0.8125rem, width 125%, 0.04em, uppercase): the product name, at the head of the night block.
- **Body** (400, 0.9375rem, line-height 1.4): reading text. Supporting lines step down to 0.875rem at weight 500 (lede, reasons, the wait's detail line, errors; the strip guide holds to 46ch). The wait's status sentence is body size at weight 700, the one bold sentence in the panel.
- **Control** (500, 1rem): text inside fields, so a phone does not zoom on focus. Buttons are 700.
- **Figure** (500, 0.875rem, width 78%, tabular numerals): the checkpoint table and the three interval cells. Route notes, level miles and popup rows use the same width at 0.8125rem; the departure field sets its date and time at the same width at control size, so the time stays in view. The seconds counted during a wait are a figure too.
- **Label** (600, 0.75rem, width 78%, 0.04em, uppercase, 1rem line): field names, the checkpoint table heading, the slider and map-key headings. Ruler figures, scale ends and the strip guide's level names use the same size without capitals; the Recommended tag and the load-rule code use it at weight 700.

### Named Rules
**The Width-Is-Role Rule.** Width carries the role, and there are three named widths besides normal: condensed (`--condensed`, 78%) for labels and figures, semi-expanded (`--semi-expanded`, 112%) for the recommendation headline, expanded (`--expanded`, 125%) for the product name and the route letter. Reading text is 100%. A width is always one of these tokens, never a literal. Expanded type is never used for a label; condensed type is never used for a sentence.

**The Tabular Rule.** Numerals are tabular everywhere (`font-variant-numeric: tabular-nums` on the root), so miles, times and wind figures line up in columns.

## Layout

A fixed 450px panel beside the map on a 100dvh grid. The panel is chart paper, closed on its map side by a 2px line in chart ink; it scrolls on its own, with a thin scrollbar in the chart's third ink, which shows over both the night block and the chart paper, and the map never scrolls. Panel padding is 22px top, 26px sides, 18px bottom.

The panel is one column read top to bottom, in two tones. The question comes first, on night: the product name, the lede 10px under it, and the trip form 16px under that. This block runs to the panel's edges: it takes back the panel's top and side padding with negative margins, pads itself by the same amounts, and ends 22px under the form. No rule sits under the product name; the change of ground is the division. The answer follows on chart paper: the result (recommendation, notices, route strips over their ruler, checkpoint table) and the provider credits pushed to the foot. While a plan is being made, the wait stands where the result will go, 24px under the night block: its progress, then the routes found. The panel scrolls to it with 12px of air above, and the result then takes its place. On a wide screen the wait is given the panel's height once the routes are found (at least 100dvh less 12px), so that scroll can bring it to the top and the result arrives without the panel moving again. The guide to reading a strip shows only until routes are found. Sections of the answer are separated by 20 to 24px and each opens with a 4px ink rule. Inside the form, fields sit 12px apart and a label sits 4px above its field; departure and load share a row (1.3fr and 1fr), and the interval control shares a row with the primary button. Fields, the interval control and the primary button share one control height (`--control-height`, 40px).

Over the map: the key at top right (12px in), the forecast slider at bottom centre (460px wide, 34px above the base map credit), a badge on each route line. The slider and the heat ramp in the key take their places when the routes are found, so the map's camera is set once, clear of both, and the plan does not move it again. An open checkpoint popup stacks above the key and the forecast panel: it is what the driver asked for.

Below 1024px the panel becomes a sheet under the map, ruled off from it by a 2px line in chart ink, with a 48px handle; it takes 45dvh once routes are found and only its form's height before that (at most 72dvh or 520px). The handle is on night, like the block beneath it, with a 28px by 4px grip in night's ink and a 1px soft rule under it, so the sheet opens with one dark band, and a folded sheet is that band alone. The control height rises to 44px, top padding drops to 16px and side padding to 18px, the key loses its heat ramp, the slider loses its scale, and map badges keep only their letter. Below 481px the departure field takes a full row, the primary button takes a full row, and the lede is dropped so the button stays on screen. The table scrolls sideways before it squeezes its figures. Under a coarse pointer everything a thumb must hit is at least 44px: the selected strip gets a 44px-tall touch target without moving the rows, the map zoom buttons are 44px square, and the secondary button and the heatmap switch are at least 44px tall.

## Elevation & Depth

Flat. There is no blurred shadow anywhere, and the map library's own shadows on popups and controls are removed. A surface that sits over the map (key, slider, badge, popup) is separated by white paper and a 1.5px ink border, nothing more; the suggestion list, which hangs over the form, by night's paper and a 1.5px line in night's ink. Inside the panel the night block and the chart paper meet with no line between them: two grounds, edge to edge.

Where `box-shadow` appears it is a zero-blur line, in the ink, paper or ground of its region: the 1px ink outline of a route strip, the 1px line under the sticky column heads, the ink ring outside a place pin's paper border, the paper halo of the strip caret, and the ground tint that runs a hovered route row 10px into each margin.

### Named Rules
**The Ruled-Not-Raised Rule.** Layers are told apart by a line and a ground, never by a shadow with blur. If a shadow value has a blur radius, it is wrong.

## Shapes

Square corners on every control, block, tag and swatch (0px radius). Line weight is the form language, and it has three working steps: 4px rules open sections (above the strip guide, the recommendation, the route list, under the table heading, and on top of an error block); 1.5px lines bound controls and overlays and draw the mile ruler; 1px lines separate rows and outline swatches. One 2px line frames the panel against the map. The night block has no rule of its own.

Weight also signals state without colour: an invalid field thickens its border to 3px, and focus is a 3px ink outline offset 2px.

Circles exist only as map point symbols: the origin pin is a disc and the destination a square so neither reads as a route letter, and checkpoints are dots on the route line. Every route line on the map is level-coloured inside an ink casing, as a road is drawn in an atlas; the selected route is the same drawing, wider and on top. Before its weather is known a route is the same casing with paper inside.

### Named Rules
**The Three Weights Rule.** 4px opens a section, 1.5px bounds a control, 1px separates rows. A new line picks one of the three by what it does.

## Components

### Buttons
- **Shape:** square, 1.5px ink border, weight 700.
- **Primary:** ink ground, paper type, 1rem, control height (40px; 44px below 1024px), 16px side padding. One per screen: "Plan trip". It stands in the night block, so it is a light button with dark type.
- **Hover / Active / Disabled:** hover moves the ground to second ink, which on night is a step dimmer; active moves 1px down; disabled is ground tint with a third-ink border, second-ink type and a progress cursor.
- **Secondary:** paper ground, ink type, 0.875rem, 7px by 14px padding. Hover inverts it. Used for retry and for playing the forecast: cream and chart ink in the panel's error box, white and near-black in the forecast panel. At least 44px tall under a coarse pointer.

### Inputs / Fields
- **Style:** paper ground, 1.5px ink border, square, control height, 10px side padding, 1rem at weight 500. The label is a condensed uppercase label in second ink 4px above. Every field is in the night block, so it is a dark field ruled and lettered in light; the placeholder is night's third ink.
- **Focus:** the global 3px ink outline, offset 2px.
- **Error:** the border thickens to 3px and a weight-600 message at 0.8125rem sits beneath, in ink (light, on night). No red.
- **Suggestions:** a list hung from the field's lower border, 1.5px ink border, rows 9px by 10px separated by soft rules, on night like the field it hangs from; the active row is inverted, light with dark type. A row sets the place's name at weight 600 and where it is (state, country) in second ink, soft rule on the inverted row, so a list of similar names can be scanned by its first words. A "Searching…" note in second ink sits under the places already found, never in their place.

### Segmented control (sampling interval)
Three equal cells inside one 1.5px ink border, divided by 1.5px ink lines, control height, set condensed at 0.875rem. The selected cell is inverted: on night, a light cell with dark type among dark cells ruled in light. The radio inputs stay in the tab order; the focused cell takes the 3px outline.

### Recommendation
A 56px inverse square (chart ink, cream letter) with the route letter beside the headline and the reasons, on chart paper. Its three outcomes step up in weight: open under a 4px rule (advised), boxed on ground tint with a 1.5px border and 4px top (caution), fully inverted (travel not advised, where the letter square flips to paper).

### Route strips (signature)
One row per route under a 4px rule, rows separated by 1px ink lines, on chart paper. A row that is not selected is two lines and no more: a head (a 22px outlined letter square, duration in semibold with distance, and a Recommended tag, inverse, condensed and uppercase, pushed right) and the strip beneath it, so the strips can be compared one above the other. The strip is a 1px-outlined bar whose width is the route's share of the longest route and whose segments are level colours in travel order. Unselected strips are 7px tall; the selected one is 16px (160ms, cubic-bezier(0.2, 0.8, 0.2, 1)) and its letter inverts.

Routes that have been found but not yet weighed against the weather are drawn in the same list before the plan arrives: each row is the head (letter, duration, distance) over a 7px strip at the route's real length on the mile scale, outlined in 1px ink and filled with ground, with the ruler beneath. Nothing is selected, tagged or clickable, and no row tints under a pointer. The plan fills the strips in.

Strips and level swatches keep their 1px outline in every region, drawn in that region's ink: dark on chart paper and on the map's white overlays, and light wherever one is set on night.

Only the selected row carries more: a condensed note with the arrival time and average risk, and the miles at each level with swatches. Moving a pointer or a finger along the selected strip places a 2px ink caret with a paper edge and replaces the note with the checkpoint under it: mile, ETA, level swatch and name, wind and gust. A pointer's readout goes when it leaves; a finger's stays after it lifts. A click or tap opens that checkpoint on the map.

One mile ruler closes the list: a 1.5px line, 6px ticks at round miles, and a condensed figure centred under every tick. The first figure starts at its tick and one at the far edge ends at its tick, so neither is cut off.

### Checkpoint table
A label-style heading over a 4px rule; sticky column heads in second ink with a 1px ink line under them; condensed tabular rows separated by soft rules, 7px vertical padding, no wrapping. Each level cell is a swatch and the level name; a load rule is a 1px-outlined code beside it (0.75rem, weight 700). Rows are clickable: hover and focus tint the row with ground. The sticky heads are backed with paper so rows pass under them. All of it takes chart paper's values.

### Map overlays
The key, the forecast panel, route badges and popups share one construction: paper ground, 1.5px ink border, square. They are outside the panel, so their paper is the page's white and their ink its near-black, whatever the panel beside them does. A route badge is a letter cell and a text cell divided by a 1.5px line; selected, the letter cell inverts. The map library's zoom control, credit and popup are restyled to the same border. Their marks are drawn, not typed: the popup's close mark is two 1.5px ink strokes, and the folded base map credit is a square ink-ruled button holding a 3px dot over a 3px by 9px bar.

### Map drawing
The ground of the map is the earth: Natural Earth's shaded relief, which the base map's style brings, drawn under everything else at 85% up to zoom 6 and fading to 45% by zoom 11, where the picture has no more detail. The base map's water is recoloured a soft blue and its grey land fills are let through at 20 to 25%, so the relief shows. The owner chose this strength from three on a comparison of one plan, knowing its price: the pale green of a calm forecast is harder to tell from green country than it was from grey.

Over that ground the map is drawn in the same hand as the panel. Every route is a level-coloured line in an ink casing with round caps and joins; the selected route is wider and on top (line 4.5 to 6px in a 6.5 to 9px casing; the others 2 to 3px in 3.5 to 5px). Checkpoints are level-coloured dots, ringed in ink on the selected route (radius 2 to 5.5px; 1.5 to 3px and no ring on the others). Each of those sizes runs from its small value at zoom 3 to its large one at zoom 6, so a whole trip on a phone does not swell into one band.

Before there is a plan the map shows what is known so far. A place picked in the form is pinned at once, origin as a disc and destination as a square (18px, ink, a 3px paper border inside a 1.5px ink ring); the map eases to one place at zoom 5, or fits both (700ms). Routes found are drawn as a route line with no colour in it yet: the ink casing and a paper core at the widths of a route that is not selected (2 to 3px in 3.5 to 5px), with no badge, checkpoint or label. The plan draws over the same roads and puts the level colours in, and the pins move to where the first route starts and ends.

Text on the map is ink with a paper halo, in the base map's own font. The selected route's checkpoints carry their ETA (11px): below the line where the route runs east-west, beside it where it runs north-south, and thinned out by the map when they would overlap. Each end of the selected route carries a two-line label, place name over departure or arrival time (12px), which is always drawn and which the ETA labels make room for.

### Forecast slider
A 1.5px ink line with a 6px run up to the chosen hour and a square paper thumb (14px by 24px) with a 1.5px ink border, the same in every browser. The hour label is weight 700; the scale beneath is condensed second ink. The panel appears when the routes are found and waits there for the heatmap: until it loads the range is drawn at 0.4 opacity and the play button takes the disabled secondary style (third-ink border and text).

### Status and errors
The wait for a plan is drawn as its two real steps: finding the routes, then reading the forecast along them. The 4px section rule is cut into two stretches, 3fr and 1fr with a 4px gap, the first longer because that step takes longer. A stretch rests in soft rule; a finished one is ink; along the one in hand a 28%-wide ink bar sweeps from end to end and back (1.3s, cubic-bezier(0.65, 0, 0.35, 1)). 12px beneath, the status sentence (body size, weight 700) names the step, and the seconds that have passed are set on its line at the right as a condensed figure (0.875rem, weight 500). A detail line follows 2px under it in second ink (0.875rem, weight 500): the step number, then the usual time, the routes found, or a plain statement that the service is slower than usual. The step changes when the server says so. Under `prefers-reduced-motion` the sweep stops and the bar rests at the start of its stretch; the finished stretch, the sentence, the seconds and the detail line remain, and the panel goes to the wait without a smooth scroll.

The wait and the error stand on chart paper, so their ink is chart ink and the resting stretch is chart's soft rule.

An error is a 1.5px ink box with a 4px top rule, the server's message, and a secondary retry button. The forecast panel's own error box, over the map, is the same box in the page's ink with a 1.5px top. A field's error in the form is text only, in night's ink.

## Do's and Don'ts

### Do:
- **Do** draw anything that has a length along a route as a strip on the shared mile scale, in travel order, with the ruler beneath.
- **Do** show selection, the active option and the most severe outcome by inversion: ink ground, paper type, both taken from the region the component sits in.
- **Do** write a component in the six role names (`--paper`, `--ink`, `--ink-2`, `--ink-3`, `--ground`, `--rule-soft`) and let its region decide their values.
- **Do** put the question on night, the answer on chart paper, and anything that floats over the map on white paper.
- **Do** pick a line by its job: 4px to open a section, 1.5px to bound a control or overlay, 1px between rows.
- **Do** set labels and figures condensed (78%), reading text at normal width, and only the product name, the route letter and the recommendation headline expanded, always through the three width tokens.
- **Do** put the level's name next to every level colour, and outline every swatch in 1px of its region's ink.
- **Do** take level colours from `frontend/src/lib/risk.ts` and apply them as data; derive anything built from them, such as the heat ramp, from that file.
- **Do** give every control a thumb must hit at least 44px under a coarse pointer.
- **Do** draw a control's mark (a close mark, an information mark) in ink strokes.
- **Do** signal errors and focus with heavier ink (3px), never with a colour.
- **Do** stop all motion under `prefers-reduced-motion`.
- **Do** show a wait as its real steps, with the seconds that have passed, and draw what is already known (places, routes, their lengths) as soon as it is known.

### Don't:
- **Don't** add an accent colour, or use a level colour for a button, link, heading, border or decoration.
- **Don't** round a control, tag, swatch or block. Circles are for map point symbols only.
- **Don't** use a shadow with blur, or a visible gradient other than the heat ramp (the heatmap and its key).
- **Don't** add a second typeface to the page, or use the expanded width for labels. Text drawn inside the map uses the base map's font and is the one exception.
- **Don't** write a neutral or a width as a literal; use a role name and a width token.
- **Don't** name a ground (`--chart-*`, `--night-*`) in a component's rule. Only the rules that set up a region do that.
- **Don't** carry the panel's cream or night onto the overlays that float on the map; they are white paper.
- **Don't** summarise a route as a by-level bar that hides where the risk falls; order on the strip is travel order.
- **Don't** animate anything that is not a change in the data.
- **Don't** show an estimate of how far along a wait is: no percentage, no bar that fills by a guess.
- **Don't** put a level colour, or a stand-in for one, on a route whose weather is not known; its strip is ground and its line on the map is paper.
