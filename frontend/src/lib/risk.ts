import type { RiskLevel } from '../api/types'

// Level names and colours only. The thresholds that decide a level live in the
// Django domain code and are never copied here.

/** Levels from least to most severe. */
export const riskLevels: RiskLevel[] = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const riskColors: Record<RiskLevel, string> = {
  low: '#2e9e5b',
  moderate: '#f2c230',
  high: '#f28c28',
  severe: '#d7352b',
  no_travel: '#7b2d8e',
}

export const riskLabels: Record<RiskLevel, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
}
