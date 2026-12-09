import type { ExpressionSpecification } from 'maplibre-gl'
import { riskColors } from '../lib/risk'

export { riskColors }

/** Paint expression that colours a feature by its `level` property. */
export const levelColor: ExpressionSpecification = [
  'match',
  ['get', 'level'],
  'low',
  riskColors.low,
  'moderate',
  riskColors.moderate,
  'high',
  riskColors.high,
  'severe',
  riskColors.severe,
  'no_travel',
  riskColors.no_travel,
  '#7a8580',
]

/**
 * Heatmap colour stops as [density, colour]. Density is the 0–1 severity the
 * API returns, so the ramp runs through the same colours as the five levels.
 */
export const heatRamp: [number, string][] = [
  [0, 'rgba(46,158,91,0)'],
  [0.06, 'rgba(46,158,91,0.35)'],
  [0.25, 'rgba(242,194,48,0.6)'],
  [0.5, 'rgba(242,140,40,0.7)'],
  [0.75, 'rgba(215,53,43,0.8)'],
  [1, 'rgba(123,45,142,0.85)'],
]

/** The same ramp as a CSS gradient, for the legend. */
export const heatRampCss = `linear-gradient(90deg, ${heatRamp
  .map(([stop, color]) => `${color} ${stop * 100}%`)
  .join(', ')})`
