import type { Feature, FeatureCollection, Point } from 'geojson'
import type { LayerSpecification } from 'maplibre-gl'
import type { Checkpoint, RiskLevel, RoutePlan } from '../api/types'
import { formatClock, formatEtaWithZone, formatMiles } from '../lib/format'
import { riskColors, riskLabels } from '../lib/risk'
import { levelColor } from './colors'
import { selectedFilter, unselectedFilter } from './routeLayers'

export const CHECKPOINTS_SOURCE = 'checkpoints'

/** Checkpoint layer ids, bottom to top. The label layer exists only when the basemap has fonts. */
export const checkpointLayerIds = ['checkpoints-unselected', 'checkpoints-selected'] as const
export const ETA_LABEL_LAYER = 'checkpoint-eta-labels'

export interface CheckpointProperties {
  route_id: string
  index: number
  level: RiskLevel
  eta_label: string
}

export type CheckpointCollection = FeatureCollection<Point, CheckpointProperties>

/** One point feature per checkpoint of every route. */
export function checkpointCollection(routes: RoutePlan[]): CheckpointCollection {
  const features: Feature<Point, CheckpointProperties>[] = routes.flatMap((route) =>
    route.checkpoints.map((checkpoint) => ({
      type: 'Feature',
      properties: {
        route_id: route.id,
        index: checkpoint.index,
        level: checkpoint.risk.level,
        eta_label: formatClock(checkpoint.eta),
      },
      geometry: { type: 'Point', coordinates: [checkpoint.lon, checkpoint.lat] },
    })),
  )
  return { type: 'FeatureCollection', features }
}

/** Circle layers for checkpoints: small and faded on other routes, larger on the selected one. */
export function checkpointLayers(selected: string | null): LayerSpecification[] {
  return [
    {
      id: 'checkpoints-unselected',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: unselectedFilter(selected),
      paint: { 'circle-color': levelColor, 'circle-radius': 3, 'circle-opacity': 0.6 },
    },
    {
      id: 'checkpoints-selected',
      type: 'circle',
      source: CHECKPOINTS_SOURCE,
      filter: selectedFilter(selected),
      paint: {
        'circle-color': levelColor,
        'circle-radius': 6,
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 2,
      },
    },
  ]
}

/**
 * ETA text beside the selected route's checkpoints. Overlap is not allowed, so
 * the map thins the labels out when zoomed out. `font` must be one the basemap lists.
 */
export function etaLabelLayer(selected: string | null, font: string[]): LayerSpecification {
  return {
    id: ETA_LABEL_LAYER,
    type: 'symbol',
    source: CHECKPOINTS_SOURCE,
    filter: selectedFilter(selected),
    layout: {
      'text-field': ['get', 'eta_label'],
      'text-font': font,
      'text-size': 11,
      'text-anchor': 'left',
      'text-offset': [0.9, 0],
      'text-allow-overlap': false,
    },
    paint: {
      'text-color': '#14251e',
      'text-halo-color': '#ffffff',
      'text-halo-width': 1.5,
    },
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
  title.textContent = `Route ${routeId} · mile ${formatMiles(checkpoint.mile).replace(' mi', '')}`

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
