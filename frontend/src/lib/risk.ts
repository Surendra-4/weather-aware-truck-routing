import type { RiskLevel } from '../api/types'
export const riskColors: Record<RiskLevel, string> = { low: '#2b8a5a', moderate: '#d58b23', high: '#d45b35', severe: '#b7353d', no_travel: '#642454' }
export const riskLabels: Record<RiskLevel, string> = { low: 'Low', moderate: 'Moderate', high: 'High', severe: 'Severe', no_travel: 'No Travel' }
