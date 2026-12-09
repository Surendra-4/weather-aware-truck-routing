import type { ExpressionSpecification, LayerSpecification } from 'maplibre-gl'

/**
 * The base map's own picture of the land in its natural colours (Natural
 * Earth shaded relief). The base map's style brings it and does not draw it.
 */
export const EARTH_SOURCE = 'ne2_shaded'
export const EARTH_LAYER = 'earth'

/**
 * How strongly the land shows. The picture is coarse: it has no more detail
 * past zoom 6, so it fades as the map closes in on a town.
 */
const strength: ExpressionSpecification = ['interpolate', ['linear'], ['zoom'], 6, 0.85, 11, 0.45]

/**
 * The land in its natural colours, under everything else on the map. At this
 * strength the pale green of a calm forecast is close to green country, so
 * routes keep their ink casing and labels their paper halo to stand clear of it.
 */
export const earthLayer: LayerSpecification = {
  id: EARTH_LAYER,
  type: 'raster',
  source: EARTH_SOURCE,
  paint: {
    'raster-opacity': strength,
    'raster-saturation': 0.05,
    'raster-contrast': -0.08,
  },
}

/** Water over the land's picture: a soft blue in place of the base map's grey. */
export const EARTH_WATER = '#b3d1e8'

/**
 * Fills of the base map that would paint grey over the land, and how much of
 * each is kept. Parks and built-up areas stay as a faint veil.
 */
export const veiledFills: Record<string, number> = {
  park: 0.25,
  landuse_residential: 0.25,
  landcover_wood: 0.2,
}
