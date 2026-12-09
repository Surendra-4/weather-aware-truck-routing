import type { Feature, FeatureCollection, LineString } from 'geojson'
import type { FilterSpecification, LayerSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel, RoutePlan } from '../api/types'
import { formatDuration, formatMiles } from '../lib/format'
import { riskColors, riskLabels } from '../lib/risk'
import { levelColor } from './colors'

export const ROUTES_SOURCE = 'routes'

/** Route layer ids, bottom to top. */
export const routeLayerIds = [
  'routes-hit',
  'routes-unselected',
  'routes-selected-casing',
  'routes-selected',
] as const

export interface RouteProperties {
  route_id: string
  level: RiskLevel
}

export type RouteCollection = FeatureCollection<LineString, RouteProperties>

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
 * Route layers, bottom to top. Selecting a route only changes the filters:
 * the other routes draw thin and faded, the selected one wide over a white casing.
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
      id: 'routes-unselected',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: unselectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': levelColor, 'line-width': 4, 'line-opacity': 0.55 },
    },
    {
      id: 'routes-selected-casing',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': '#ffffff', 'line-width': 9 },
    },
    {
      id: 'routes-selected',
      type: 'line',
      source: ROUTES_SOURCE,
      filter: selectedFilter(selected),
      layout: roundLine,
      paint: { 'line-color': levelColor, 'line-width': 6 },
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

/** A clickable badge with the route letter, travel time, distance and worst level. */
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
  letter.style.background = riskColors[route.summary.worst_level]

  const text = document.createElement('span')
  text.className = 'route-badge-text'
  text.textContent = `${formatDuration(route.duration_s)} · ${formatMiles(route.distance_mi)}`

  badge.append(letter, text)
  badge.addEventListener('click', (event) => {
    // Keep the click from also reaching the map, which would look for a route under the badge.
    event.stopPropagation()
    onSelect(route.id)
  })
  return badge
}

/** A pin for the trip's origin or destination. */
export function placePin(kind: 'origin' | 'destination', label: string): HTMLElement {
  const pin = document.createElement('div')
  pin.className = `place-pin place-pin-${kind}`
  pin.title = label
  pin.setAttribute('role', 'img')
  pin.setAttribute('aria-label', `${kind === 'origin' ? 'Origin' : 'Destination'}: ${label}`)
  // A symbol, not a letter: letters would be confused with the route letters A, B and C.
  pin.textContent = kind === 'origin' ? '●' : '■'
  return pin
}
