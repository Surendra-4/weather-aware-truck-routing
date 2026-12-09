import type { Feature, FeatureCollection, Point } from 'geojson'
import type { ExpressionSpecification, HeatmapLayerSpecification } from 'maplibre-gl'
import { heatRamp } from './colors'

export const HEAT_SOURCE = 'heat'
export const HEAT_LAYER = 'heatmap'

export type HeatCollection = FeatureCollection<Point, { w: number }>

/** Width of the world in Web Mercator metres. */
const WORLD_WIDTH_M = 40075016.686

/**
 * Heatmap radius in pixels at zoom 0 for a grid of the given cell size.
 * It equals two cell widths, with the world 512 px wide at zoom 0.
 */
export function heatRadiusBase(cellSizeM: number): number {
  return ((2 * cellSizeM) / WORLD_WIDTH_M) * 512
}

/** Radius that doubles with every zoom level, so it stays two cells wide on the ground. */
export function heatmapRadius(cellSizeM: number): ExpressionSpecification {
  const base = heatRadiusBase(cellSizeM)
  return ['interpolate', ['exponential', 2], ['zoom'], 0, base, 22, base * 2 ** 22]
}

/**
 * The heatmap layer. With a radius of two cells and intensity 0.9, a uniform
 * field of weight `w` draws at density `w`, so the colour ramp reads as severity.
 */
export function heatmapLayer(cellSizeM: number): HeatmapLayerSpecification {
  const color: unknown[] = ['interpolate', ['linear'], ['heatmap-density']]
  for (const [stop, value] of heatRamp) color.push(stop, value)
  return {
    id: HEAT_LAYER,
    type: 'heatmap',
    source: HEAT_SOURCE,
    paint: {
      'heatmap-weight': ['get', 'w'],
      'heatmap-radius': heatmapRadius(cellSizeM),
      'heatmap-intensity': 0.9,
      'heatmap-color': color as ExpressionSpecification,
      'heatmap-opacity': 0.75,
    },
  }
}

/** One point feature per grid cell. The API sends cells as [lat, lon]. */
export function heatmapCollection(points: [number, number][]): HeatCollection {
  const features: Feature<Point, { w: number }>[] = points.map(([lat, lon]) => ({
    type: 'Feature',
    properties: { w: 0 },
    geometry: { type: 'Point', coordinates: [lon, lat] },
  }))
  return { type: 'FeatureCollection', features }
}
