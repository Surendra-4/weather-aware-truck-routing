import type { Feature, FeatureCollection, Point } from 'geojson'
import type { FilterSpecification, LayerSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel, RoutePlan, TripPlan } from '../api/types'
import { formatClock, formatEtaWithZone, formatMileNumber } from '../lib/format'
import { riskColors, riskLabels } from '../lib/risk'
import { INK, PAPER, levelColor } from './colors'
import { byZoom, selectedFilter, unselectedFilter } from './routeLayers'

export const CHECKPOINTS_SOURCE = 'checkpoints'
export const PLACES_SOURCE = 'places'

/** Checkpoint layer ids, bottom to top. The label layer exists only when the basemap has fonts. */
export const checkpointLayerIds = ['checkpoints-unselected', 'checkpoints-selected'] as const
/**
 * The ETA label layers. A label must not sit on its own route's line, so a
 * stretch that runs east-west is labelled below the line (the badges sit above
 * it) and a stretch that runs north-south is labelled beside it.
 */
export const ETA_LABELS = [
  { id: 'checkpoint-eta-labels', upright: false, anchors: ['top'] },
  { id: 'checkpoint-eta-labels-beside', upright: true, anchors: ['left', 'right'] },
] as const
export const PLACE_LABEL_LAYER = 'place-labels'

interface CheckpointProperties {
  route_id: string
  index: number
  level: RiskLevel
  eta_label: string
  /** True for a route's first and last checkpoint, which the place labels speak for. */
  edge: boolean
  /** True where the route runs more north-south than east-west. */
  upright: boolean
}

interface Position {
  lat: number
  lon: number
}

/** How far north and how far east one position is from another, in comparable units. */
function offset(from: Position, to: Position): { north: number; east: number } {
  return {
    north: to.lat - from.lat,
    east: (to.lon - from.lon) * Math.cos((from.lat * Math.PI) / 180),
  }
}

type CheckpointCollection = FeatureCollection<Point, CheckpointProperties>

/** One point feature per checkpoint of every route. */
export function checkpointCollection(routes: RoutePlan[]): CheckpointCollection {
  const features: Feature<Point, CheckpointProperties>[] = routes.flatMap((route) =>
    route.checkpoints.map((checkpoint, position) => {
      const last = route.checkpoints.length - 1
      // The line's direction here, from the checkpoint before to the one after.
      const run = offset(
        route.checkpoints[Math.max(0, position - 1)],
        route.checkpoints[Math.min(last, position + 1)],
      )
      return {
        type: 'Feature',
        properties: {
          route_id: route.id,
          index: checkpoint.index,
          level: checkpoint.risk.level,
          eta_label: formatClock(checkpoint.eta),
          edge: position === 0 || position === last,
          upright: Math.abs(run.north) > Math.abs(run.east),
        },
        geometry: { type: 'Point', coordinates: [checkpoint.lon, checkpoint.lat] },
      }
    }),
  )
  return { type: 'FeatureCollection', features }
}

interface PlaceProperties {
  route_id: string
  label: string
  /** Which edge of the label faces the pin: 'top' sets the label below it, 'bottom' above. */
  anchor: 'top' | 'bottom'
}

/**
 * The two ends of every route, each labelled with the place name and that
 * route's departure or arrival time. Only the selected route's pair is drawn.
 * A label sits above its pin, unless the route leaves the pin northwards: then
 * it sits below, clear of the line.
 */
export function placeCollection(plan: TripPlan | null): FeatureCollection<Point, PlaceProperties> {
  if (!plan) return { type: 'FeatureCollection', features: [] }
  const { origin, destination } = plan.trip
  const features = plan.routes.flatMap((route) => {
    const stops = route.checkpoints
    const last = stops.length - 1
    return [
      { place: origin, checkpoint: stops[0], next: stops[Math.min(1, last)] },
      { place: destination, checkpoint: stops[last], next: stops[Math.max(0, last - 1)] },
    ].map(({ place, checkpoint, next }) => {
      const run = offset(checkpoint, next)
      const northwards = run.north > 0 && run.north > Math.abs(run.east) / 3
      return {
        type: 'Feature' as const,
        properties: {
          route_id: route.id,
          label: `${place.label.split(',')[0]}\n${formatClock(checkpoint.eta)}`,
          anchor: northwards ? ('top' as const) : ('bottom' as const),
        },
        geometry: { type: 'Point' as const, coordinates: [checkpoint.lon, checkpoint.lat] },
      }
    })
  })
  return { type: 'FeatureCollection', features }
}

/** Circle layers for checkpoints: small on other routes, ringed in ink on the selected one. */
export function checkpointLayers(selected: string | null): LayerSpecification[] {
  return [
    {
      id: 'checkpoints-unselected',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: unselectedFilter(selected),
      paint: { 'circle-color': levelColor, 'circle-radius': byZoom(1.5, 3) },
    },
    {
      id: 'checkpoints-selected',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: selectedFilter(selected),
      paint: {
        'circle-color': levelColor,
        'circle-radius': byZoom(2, 5.5),
        'circle-stroke-color': INK,
        'circle-stroke-width': byZoom(0.75, 1.5),
      },
    },
  ]
}

/** The selected route's checkpoints between its two ends, on stretches of one direction. */
export function etaLabelFilter(routeId: string | null, upright: boolean): FilterSpecification {
  return [
    'all',
    // Written out: the type of a filter does not let selectedFilter() be nested here.
    ['==', ['get', 'route_id'], routeId ?? ''],
    ['!', ['get', 'edge']],
    ['==', ['get', 'upright'], upright],
  ]
}

const labelPaint = {
  'text-color': INK,
  'text-halo-color': PAPER,
  'text-halo-width': 1.5,
} as const

/**
 * ETA text by the selected route's checkpoints, off the line (see ETA_LABELS).
 * Overlap is not allowed, so the map thins the labels out when zoomed out.
 * `font` must be one the basemap lists.
 */
export function etaLabelLayers(selected: string | null, font: string[]): LayerSpecification[] {
  return ETA_LABELS.map(({ id, upright, anchors }) => ({
    id,
    type: 'symbol',
    source: CHECKPOINTS_SOURCE,
    filter: etaLabelFilter(selected, upright),
    layout: {
      'text-field': ['get', 'eta_label'],
      'text-font': font,
      'text-size': 11,
      'text-variable-anchor': [...anchors],
      'text-radial-offset': 0.9,
      'text-padding': 4,
      'text-allow-overlap': false,
    },
    paint: labelPaint,
  }))
}

/**
 * The place name and time by each end of the selected route. It is always
 * drawn, and it sits above the ETA labels, so they make room for it. Its
 * padding reaches past the pin beside it, which the map's label placement
 * cannot see, so no ETA label ends up half under a pin.
 */
export function placeLabelLayer(selected: string | null, font: string[]): LayerSpecification {
  return {
    id: PLACE_LABEL_LAYER,
    type: 'symbol',
    source: PLACES_SOURCE,
    filter: selectedFilter(selected),
    layout: {
      'text-field': ['get', 'label'],
      'text-font': font,
      'text-size': 12,
      'text-line-height': 1.15,
      'text-anchor': ['get', 'anchor'],
      'text-offset': [
        'case',
        ['==', ['get', 'anchor'], 'top'],
        ['literal', [0, 1.1]],
        ['literal', [0, -1.1]],
      ],
      'text-padding': 26,
      'text-allow-overlap': true,
    },
    paint: { ...labelPaint, 'text-halo-width': 2 },
  }
}

/**
 * Which factors set the checkpoint's level: those whose own level equals it.
 * The load rule is named when it raised the wind level, for example
 * "wind (load rule L2)".
 */
export function setByText(checkpoint: Checkpoint): string {
  const { risk } = checkpoint
  const factors: string[] = []
  if (risk.wind_level === risk.level) {
    factors.push(risk.load_rule ? `wind (load rule ${risk.load_rule})` : 'wind')
  }
  if (risk.rain_level === risk.level) factors.push('rain')
  if (risk.snow_level === risk.level) factors.push('snow')
  return factors.join(', ')
}

function row(label: string, value: string): HTMLElement {
  const line = document.createElement('div')
  line.className = 'checkpoint-popup-row'
  const name = document.createElement('span')
  name.textContent = label
  const text = document.createElement('strong')
  text.textContent = value
  line.append(name, text)
  return line
}

/** Popup content for one checkpoint: the raw values beside the level they produce. */
export function checkpointPopup(routeId: string, checkpoint: Checkpoint): HTMLElement {
  const { weather, risk } = checkpoint
  const root = document.createElement('div')
  root.className = 'checkpoint-popup'

  const title = document.createElement('p')
  title.className = 'checkpoint-popup-title'
  title.textContent = `Route ${routeId} · mile ${formatMileNumber(checkpoint.mile)}`

  const level = document.createElement('p')
  level.className = 'checkpoint-popup-level'
  const dot = document.createElement('i')
  dot.className = 'risk-dot'
  dot.style.background = riskColors[risk.level]
  level.append(dot, riskLabels[risk.level])

  const setBy = document.createElement('p')
  setBy.className = 'checkpoint-popup-set-by'
  setBy.textContent = `Set by: ${setByText(checkpoint)}`

  root.append(
    title,
    row('ETA', formatEtaWithZone(checkpoint.eta)),
    row('Wind', `${weather.wind_mph.toFixed(1)} mph`),
    row('Gust', `${weather.gust_mph.toFixed(1)} mph`),
    row('Rain', `${weather.rain_in_hr.toFixed(3)} in/hr`),
    row('Snow', `${weather.snow_in_hr.toFixed(3)} in/hr`),
    level,
    setBy,
  )
  return root
}
