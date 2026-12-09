import { useEffect, useState } from 'react'
import type { RoutePreview, RoutesFound } from '../api/types'
import { formatMileNumber } from '../lib/format'

/** A wait this long is past what finding routes usually takes, and the page says so. */
const SLOW_AFTER_S = 12

interface PlanProgressProps {
  /** When the wait began, in milliseconds since the epoch. */
  startedAt: number
  /** The routes, once the routing service has found them. */
  found: RoutesFound | null
}

/** Whole seconds since a moment, counted up once a second. */
function useSecondsSince(startedAt: number): number {
  const [now, setNow] = useState(startedAt)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return Math.max(0, Math.floor((now - startedAt) / 1000))
}

/** "3 routes found, 1,007 to 1,340 mi." */
function routesFound(routes: RoutePreview[]): string {
  const miles = routes.map((route) => Math.round(route.distance_mi))
  const [shortest, longest] = [Math.min(...miles), Math.max(...miles)]
  const span =
    shortest === longest
      ? formatMileNumber(longest)
      : `${formatMileNumber(shortest)} to ${formatMileNumber(longest)}`
  return `${routes.length} ${routes.length === 1 ? 'route' : 'routes'} found, ${span} mi.`
}

/**
 * The wait for a plan, as its two real steps: the routing service finds the
 * routes, then the forecast is read along them. The step changes when the
 * server says so, and the seconds are the seconds that have passed. Nothing
 * here is an estimate of how far along the wait is.
 */
export function PlanProgress({ startedAt, found }: PlanProgressProps) {
  const seconds = useSecondsSince(startedAt)
  return (
    <section className="plan-progress" aria-label="Planning the trip">
      {/* One stretch for each step. The first is longer because it takes longer. */}
      <div className="plan-steps" aria-hidden="true">
        <i className={found ? 'done' : 'active'} />
        <i className={found ? 'active' : undefined} />
      </div>
      <div className="plan-progress-head">
        <p className="plan-status" role="status">
          {found
            ? `Reading the forecast at ${found.checkpoints} checkpoints`
            : 'Finding truck routes'}
        </p>
        {/* Not read out: a count that changes every second is noise to a screen reader. */}
        <span className="plan-elapsed" aria-hidden="true">
          {seconds} s
        </span>
      </div>
      <p className="plan-detail">
        {found
          ? `Step 2 of 2. ${routesFound(found.routes)}`
          : seconds >= SLOW_AFTER_S
            ? 'Step 1 of 2. Slower than usual: the routing service has not answered yet.'
            : 'Step 1 of 2. This usually takes 4 to 8 seconds.'}
      </p>
    </section>
  )
}
