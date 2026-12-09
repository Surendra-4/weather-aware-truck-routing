import type { Feature, FeatureCollection, LineString, Point } from 'geojson'
import type { ExpressionSpecification, FilterSpecification, LayerSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel, RoutePlan, RoutePreview } from '../api/types'
import { formatDuration, formatMiles } from '../lib/format'
import { riskLabels } from '../lib/risk'
import { INK, PAPER, levelColor } from './colors'

export const ROUTES_SOURCE = 'routes'
/** Source for routes that have been found but not yet weighed against the weather. */
export const PREVIEW_ROUTES = 'routes-preview'
/** Their two layers, bottom to top. */
export const previewLayerIds = ['routes-preview-casing', 'routes-preview'] as const
/** Source and layer that hold each badge's place among the map's labels. */
export const BADGE_KEEPOUTS = 'badge-keepouts'

/** Route layer ids, bottom to top. */
export const routeLayerIds = [
  'routes-hit',
  'routes-unselected-casing',
  'routes-unselected',
  'routes-selected-casing',
  'routes-selected',
] as const

interface RouteProperties {
  route_id: string
  level: RiskLevel
}

type RouteCollection = FeatureCollection<LineString, RouteProperties>

/** One line feature per risk-coloured segment of every route. */
export function routeCollection(routes: RoutePlan[]): RouteCollection {
  const features: Feature<LineString, RouteProperties>[] = routes.flatMap((route) =>
    route.segments.map((segment) => ({
      type: 'Feature',
      properties: { route_id: route.id, level: segment.level },
      geometry: { type: 'LineString', coordinates: segment.coordinates },
    })),
  )
  return { type: 'FeatureCollection', features }
}

/** One line per route of a plan in the making. */
export function previewCollection(routes: RoutePreview[]): FeatureCollection<LineString> {
  return {
    type: 'FeatureCollection',
    features: routes.map((route) => ({
      type: 'Feature',
      properties: {},
      geometry: { type: 'LineString', coordinates: route.coordinates },
    })),
  }
}

/** Filter matching the selected route's features. */
export function selectedFilter(routeId: string | null): FilterSpecification {
  return ['==', ['get', 'route_id'], routeId ?? '']
}

/** Filter matching every other route's features. */
export function unselectedFilter(routeId: string | null): FilterSpecification {
  return ['!=', ['get', 'route_id'], routeId ?? '']
}

const roundLine = { 'line-cap': 'round', 'line-join': 'round' } as const

/**
 * A size in pixels that grows from a zoomed-out map (a whole trip on a phone)
 * to a close one, so lines and checkpoints never swell into one band.
 */
export function byZoom(far: number, near: number): ExpressionSpecification {
  return ['interpolate', ['linear'], ['zoom'], 3, far, 6, near]
}

/**
 * Routes whose weather is not known yet: a route line's ink casing with paper
 * where its colour will be, at the widths of a route that is not selected. The
 * plan draws over the same roads and pours the colour in.
 */
export const previewLayers: LayerSpecification[] = [
  {
    id: 'routes-preview-casing',
    type: 'line',
    source: PREVIEW_ROUTES,
    layout: roundLine,
    paint: { 'line-color': INK, 'line-width': byZoom(3.5, 5) },
  },
  {
    id: 'routes-preview',
    type: 'line',
    source: PREVIEW_ROUTES,
    layout: roundLine,
    paint: { 'line-color': PAPER, 'line-width': byZoom(2, 3) },
  },
]

/**
 * Route layers, bottom to top. Every route is a level-coloured line inside an
 * ink casing, as a road is drawn in an atlas. Selecting a route only changes the filters: the selected one
 * draws wider, on top of the others.
 */
export function routeLayers(selected: string | null): LayerSpecification[] {
  return [
    {
      // A wide invisible line, so a route is easy to click or tap.
      id: 'routes-hit',
      type: 'line',
      source: ROUTES_SOURCE,
      layout: roundLine,
      paint: { 'line-width': 18, 'line-opacity': 0 },
    },
    {
      id: 'routes-unselected-casing',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: unselectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': INK, 'line-width': byZoom(3.5, 5) },
    },
    {
      id: 'routes-unselected',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: unselectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': levelColor, 'line-width': byZoom(2, 3) },
    },
    {
      id: 'routes-selected-casing',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': INK, 'line-width': byZoom(6.5, 9) },
    },
    {
      id: 'routes-selected',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': levelColor, 'line-width': byZoom(4.5, 6) },
    },
  ]
}

/** Share of each route's length where its badge sits, so badges do not stack. */
const BADGE_POSITION: Record<string, number> = { A: 0.35, B: 0.5, C: 0.65 }

/** The checkpoint nearest the badge position for this route. */
export function badgeCheckpoint(route: RoutePlan): Checkpoint {
  const target = route.distance_mi * (BADGE_POSITION[route.id] ?? 0.5)
  return route.checkpoints.reduce((best, checkpoint) =>
    Math.abs(checkpoint.mile - target) < Math.abs(best.mile - target) ? checkpoint : best,
  )
}

/** The figures a badge shows beside its letter. */
function badgeFigures(route: RoutePlan): string {
  return `${formatDuration(route.duration_s)} · ${formatMiles(route.distance_mi)}`
}

/**
 * One point per badge, with text about as wide as the badge is on screen: the
 * letter alone where the page shows only the letter. The map never shows this
 * text. It only takes the badge's place when the map sets out its labels, so
 * no time label is put where a badge will cover it.
 */
export function badgeKeepouts(
  routes: RoutePlan[],
  letterOnly: boolean,
): FeatureCollection<Point, { text: string }> {
  return {
    type: 'FeatureCollection',
    features: routes.map((route) => {
      const at = badgeCheckpoint(route)
      return {
        type: 'Feature',
        properties: { text: letterOnly ? route.id : `${route.id}    ${badgeFigures(route)}` },
        geometry: { type: 'Point', coordinates: [at.lon, at.lat] },
      }
    }),
  }
}

/** The unseen text of `badgeKeepouts`, set where a badge floats: above its checkpoint. */
export function badgeKeepoutLayer(font: string[]): LayerSpecification {
  return {
    id: BADGE_KEEPOUTS,
    type: 'symbol',
    source: BADGE_KEEPOUTS,
    layout: {
      'text-field': ['get', 'text'],
      'text-font': font,
      'text-size': 13,
      'text-anchor': 'bottom',
      'text-offset': [0, -1.1],
      'text-padding': 8,
      'text-allow-overlap': true,
    },
    paint: { 'text-color': 'rgba(0, 0, 0, 0)' },
  }
}

/** A clickable badge with the route letter, travel time and distance. */
export function routeBadge(route: RoutePlan, onSelect: (routeId: string) => void): HTMLElement {
  const badge = document.createElement('button')
  badge.type = 'button'
  badge.className = 'route-badge'
  badge.dataset.routeId = route.id
  badge.setAttribute(
    'aria-label',
    `Select route ${route.id}: ${formatDuration(route.duration_s)}, ${formatMiles(route.distance_mi)}, ` +
      `worst level ${riskLabels[route.summary.worst_level]}`,
  )

  const letter = document.createElement('span')
  letter.className = 'route-badge-letter'
  letter.textContent = route.id

  const text = document.createElement('span')
  text.className = 'route-badge-text'
  text.textContent = badgeFigures(route)

  badge.append(letter, text)
  badge.addEventListener('click', (event) => {
    // Keep the click from also reaching the map, which would look for a route under the badge.
    event.stopPropagation()
    onSelect(route.id)
  })
  return badge
}

/** A pin for the trip's origin (a disc) or destination (a square). */
export function placePin(kind: 'origin' | 'destination', label: string): HTMLElement {
  const pin = document.createElement('div')
  pin.className = `place-pin place-pin-${kind}`
  pin.title = label
  pin.setAttribute('role', 'img')
  pin.setAttribute('aria-label', `${kind === 'origin' ? 'Origin' : 'Destination'}: ${label}`)
  return pin
}
