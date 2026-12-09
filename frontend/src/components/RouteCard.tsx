import type { RoutePlan } from '../api/types'
import { formatDuration, formatEtaWithZone, formatMileNumber, formatMiles } from '../lib/format'
import { riskColors, riskLabels, riskLevels } from '../lib/risk'

interface RouteCardProps {
  route: RoutePlan
  selected: boolean
  onSelect: () => void
}

/** One route's summary: time, distance, arrival, miles at each risk level and average risk. */
export function RouteCard({ route, selected, onSelect }: RouteCardProps) {
  const { summary } = route
  const levels = riskLevels.filter((level) => summary.miles_by_level[level] > 0)
  return (
    <button
      type="button"
      className={`route-card${selected ? ' selected' : ''}`}
      aria-pressed={selected}
      onClick={onSelect}
    >
      <span className="route-card-top">
        <span className="route-id">{route.id}</span>
        <strong>Route {route.id}</strong>
        {route.recommended && <span className="recommended">Recommended</span>}
        <span className="route-rank">#{route.rank}</span>
      </span>
      <span className="route-metrics">
        <span>
          <b>{formatDuration(route.duration_s)}</b>
          <small>drive time</small>
        </span>
        <span>
          <b>{formatMiles(route.distance_mi)}</b>
          <small>distance</small>
        </span>
        <span>
          <b>
            <i className="risk-dot" style={{ background: riskColors[summary.worst_level] }} />
            {riskLabels[summary.worst_level]}
          </b>
          <small>worst level</small>
        </span>
      </span>
      <span className="route-arrival">Arrives {formatEtaWithZone(route.arrive_at)}</span>
      <span className="level-bar" aria-hidden="true">
        {levels.map((level) => (
          <i
            key={level}
            style={{ flexGrow: summary.miles_by_level[level], background: riskColors[level] }}
          />
        ))}
      </span>
      <span className="level-miles">
        {levels.map((level) => (
          <span key={level}>
            <i className="risk-dot" style={{ background: riskColors[level] }} />
            {riskLabels[level]} {formatMileNumber(summary.miles_by_level[level])} mi
          </span>
        ))}
      </span>
      <span className="route-average">Avg risk {summary.average_risk.toFixed(2)} (0–4)</span>
    </button>
  )
}
