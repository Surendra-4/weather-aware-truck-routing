import type { Checkpoint, RoutePlan } from '../api/types'
import { RouteCard } from './RouteCard'

interface RouteListProps {
  routes: RoutePlan[]
  selectedId: string | null
  onSelect: (routeId: string) => void
  /** Open a checkpoint of the selected route on the map. */
  onOpenCheckpoint?: (checkpoint: Checkpoint) => void
}

/** Tick spacings to choose from, in miles. */
const RULER_STEPS_MI = [5, 10, 25, 50, 100, 250, 500, 1000]
const RULER_MAX_TICKS = 6
/** Past this share of the width a label centred under its tick would be cut off, so it ends at the tick. */
const RULER_FLIP_LABEL = 0.95

/** The mile scale under the strips, with round-number ticks. */
function MileRuler({ scaleMi }: { scaleMi: number }) {
  const step =
    RULER_STEPS_MI.find((miles) => scaleMi / miles <= RULER_MAX_TICKS) ?? RULER_STEPS_MI.at(-1)!
  const ticks = Array.from({ length: Math.floor(scaleMi / step) + 1 }, (_, index) => index * step)
  return (
    <div className="strip-ruler" aria-hidden="true">
      {ticks.map((mile) => (
        <span
          key={mile}
          className={mile / scaleMi > RULER_FLIP_LABEL ? 'flipped' : undefined}
          style={{ left: `${(mile / scaleMi) * 100}%` }}
        >
          {mile.toLocaleString('en-US')}
          {mile === 0 && ' mi'}
        </span>
      ))}
    </div>
  )
}

/**
 * The route options in the routing service's order (A, B, C), drawn as strips
 * on one mile scale so their lengths and risky stretches can be compared.
 */
export function RouteList({ routes, selectedId, onSelect, onOpenCheckpoint }: RouteListProps) {
  const scaleMi = Math.max(1, ...routes.map((route) => route.distance_mi))
  return (
    <div className="route-list" role="group" aria-label="Route options">
      {routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          scaleMi={scaleMi}
          selected={route.id === selectedId}
          onSelect={() => onSelect(route.id)}
          onOpenCheckpoint={onOpenCheckpoint}
        />
      ))}
      <MileRuler scaleMi={scaleMi} />
    </div>
  )
}
