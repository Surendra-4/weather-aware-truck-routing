import type { StyleSpecification } from 'maplibre-gl'
import { GROUND } from './colors'

const OPEN_FREE_MAP_STYLE = 'https://tiles.openfreemap.org/styles/positron'

/** True when the app is running under the mocked browser tests. */
export const isE2E = import.meta.env.VITE_E2E === '1'

/** One background layer and no network requests, for the browser tests. */
const blankStyle: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': GROUND } }],
}

/** OpenStreetMap raster tiles, used when the vector style cannot be loaded. */
export const rasterFallbackStyle: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      maxzoom: 19,
      attribution:
        '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    },
  },
  layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
}

/** The style the map starts with. */
export function initialStyle(): string | StyleSpecification {
  if (isE2E) return blankStyle
  return import.meta.env.VITE_MAP_STYLE_URL || OPEN_FREE_MAP_STYLE
}
