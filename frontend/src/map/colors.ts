import type { ExpressionSpecification } from 'maplibre-gl'
import { riskColors } from '../lib/risk'

export { riskColors }

// The page's neutrals (src/index.css). Map paint cannot read CSS variables.
export const INK = '#111111'
export const PAPER = '#ffffff'
export const GROUND = '#f3f3f1'
const INK_3 = '#6b6b6b'

/** A "#rrggbb" colour at an opacity, as "rgba(r,g,b,a)". */
function tint(hex: string, alpha: number): string {
  const channels = [1, 3, 5].map((start) => parseInt(hex.slice(start, start + 2), 16))
  return `rgba(${channels.join(',')},${alpha})`
}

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
  INK_3,
]

/**
 * Heatmap colour stops as [density, colour]. Density is the 0–1 severity the
 * API returns, so the ramp runs through the same colours as the five levels.
 */
export const heatRamp: [number, string][] = [
  [0, tint(riskColors.low, 0)],
  [0.06, tint(riskColors.low, 0.35)],
  [0.25, tint(riskColors.moderate, 0.6)],
  [0.5, tint(riskColors.high, 0.7)],
  [0.75, tint(riskColors.severe, 0.8)],
  [1, tint(riskColors.no_travel, 0.85)],
]

/** The same ramp as a CSS gradient, for the legend. */
export const heatRampCss = `linear-gradient(90deg, ${heatRamp
  .map(([stop, color]) => `${color} ${stop * 100}%`)
  .join(', ')})`
