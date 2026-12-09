import { useState, type MouseEvent, type PointerEvent } from 'react'
import type { Checkpoint, RoutePlan } from '../api/types'
import {
  formatDuration,
  formatEta,
  formatEtaWithZone,
  formatMileNumber,
  formatMiles,
} from '../lib/format'
import { riskColors, riskLabels, riskLevels } from '../lib/risk'

interface RouteCardProps {
  route: RoutePlan
  /** The miles the full width stands for: the longest route's distance. */
  scaleMi: number
  selected: boolean
  onSelect: () => void
  /** Open one of this route's checkpoints on the map. */
  onOpenCheckpoint?: (checkpoint: Checkpoint) => void
}

interface RouteHeadProps {
  id: string
  durationS: number
  distanceMi: number
  recommended?: boolean
}

/** The first line of a route's row: its letter, drive time and distance. */
export function RouteHead({ id, durationS, distanceMi, recommended = false }: RouteHeadProps) {
  return (
    <span className="route-head">
      <span className="route-id" aria-hidden="true">
        {id}
      </span>
      <span className="visually-hidden">Route {id}</span>
      <span className="route-facts">
        <b>{formatDuration(durationS)}</b> · {formatMiles(distanceMi)}
      </span>
      {recommended && <span className="recommended">Recommended</span>}
    </span>
  )
}

/** The checkpoint nearest a horizontal position on the strip. */
function checkpointAt(route: RoutePlan, strip: Element, clientX: number): Checkpoint | null {
  const box = strip.getBoundingClientRect()
  if (box.width === 0 || route.checkpoints.length === 0) return null
  const share = Math.min(1, Math.max(0, (clientX - box.left) / box.width))
  const mile = share * route.distance_mi
  return route.checkpoints.reduce((best, checkpoint) =>
    Math.abs(checkpoint.mile - mile) < Math.abs(best.mile - mile) ? checkpoint : best,
  )
}

/**
 * One route as a strip on the shared mile scale: its risk levels in travel
 * order, so the driver sees where a bad stretch falls and not only how long it
 * is. The selected route also gives its arrival, average risk and the miles at
 * each level; the others stay two lines tall, so the strips can be compared.
 *
 * The selected strip can be read with the pointer or a finger: moving along it
 * names the checkpoint underneath, and a click or tap opens it on the map.
 */
export function RouteCard({
  route,
  scaleMi,
  selected,
  onSelect,
  onOpenCheckpoint,
}: RouteCardProps) {
  const [pointed, setPointed] = useState<Checkpoint | null>(null)
  const { summary } = route
  const levels = riskLevels.filter((level) => summary.miles_by_level[level] > 0)
  const shown = selected ? pointed : null

  // The handlers sit on the track, which is a taller target than the strip inside it.
  const point = (event: PointerEvent<HTMLElement>) => {
    if (!selected) return
    const next = checkpointAt(route, event.currentTarget.firstElementChild!, event.clientX)
    setPointed((current) => (current?.index === next?.index ? current : next))
  }

  // A finger leaves the strip when it lifts; what it last read stays on screen.
  const leave = (event: PointerEvent<HTMLElement>) => {
    if (event.pointerType !== 'touch') setPointed(null)
  }

  const click = (event: MouseEvent<HTMLButtonElement>) => {
    const track = (event.target as Element).closest('.route-strip-track')
    // The checkpoint already read out is the one to open. A phone may report a
    // tap's click a few pixels from where the finger was.
    const checkpoint =
      selected && track
        ? (pointed ?? checkpointAt(route, track.firstElementChild!, event.clientX))
        : null
    if (checkpoint && onOpenCheckpoint) {
      onOpenCheckpoint(checkpoint)
      return
    }
    setPointed(null)
    onSelect()
  }

  return (
    <button
      type="button"
      className={`route-card${selected ? ' selected' : ''}`}
      aria-pressed={selected}
      onClick={click}
    >
      <RouteHead
        id={route.id}
        durationS={route.duration_s}
        distanceMi={route.distance_mi}
        recommended={route.recommended}
      />
      <span
        className="route-strip-track"
        aria-hidden="true"
        onPointerDown={point}
        onPointerMove={point}
        onPointerLeave={leave}
      >
        <span className="route-strip" style={{ width: `${(route.distance_mi / scaleMi) * 100}%` }}>
          {route.segments.map((segment) => (
            <i
              key={segment.from_mi}
              style={{
                flexGrow: segment.to_mi - segment.from_mi,
                background: riskColors[segment.level],
              }}
            />
          ))}
          {shown && (
            <i
              className="strip-caret"
              style={{ left: `${(shown.mile / route.distance_mi) * 100}%` }}
            />
          )}
        </span>
      </span>
      {selected && (
        <>
          {shown ? (
            <span className="route-note">
              Mile {formatMileNumber(shown.mile)} · {formatEta(shown.eta)} ·{' '}
              <i className="risk-dot" style={{ background: riskColors[shown.risk.level] }} />
              {riskLabels[shown.risk.level]} · wind {shown.weather.wind_mph.toFixed(0)} / gust{' '}
              {shown.weather.gust_mph.toFixed(0)} mph
            </span>
          ) : (
            <span className="route-note">
              Arrives {formatEtaWithZone(route.arrive_at)} · Avg risk{' '}
              {summary.average_risk.toFixed(2)} (0–4)
            </span>
          )}
          <span className="level-miles">
            {levels.map((level) => (
              <span key={level}>
                <i className="risk-dot" style={{ background: riskColors[level] }} />
                {riskLabels[level]} {formatMiles(summary.miles_by_level[level])}
              </span>
            ))}
          </span>
        </>
      )}
    </button>
  )
}
