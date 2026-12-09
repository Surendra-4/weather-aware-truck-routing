import { useEffect, useState } from 'react'
import type { RoutePreview, RoutesFound } from '../api/types'
import { formatMileNumber } from '../lib/format'

/**
 * What the routing service usually takes to find three truck routes, in
 * seconds, as measured on the hosted site (PROGRESS.md, "The wait for a plan").
 */
const USUAL_ROUTES_S = [3, 6] as const
/** A step that has taken this many seconds is past its usual time, and the page says so. */
const SLOW_ROUTES_AFTER_S = 12
const SLOW_FORECAST_AFTER_S = 8

interface PlanProgressProps {
  /** True while a plan is being fetched. Until then this takes no room. */
  waiting: boolean
  /** When the wait began, in milliseconds since the epoch. */
  startedAt: number
  /** The routes, once the routing service has found them. */
  found: RoutesFound | null
  /** When they were found, in milliseconds since the epoch. */
  foundAt: number
}

/** The time, read again once a second while something is being waited for. */
function useClock(running: boolean, since: number): number {
  const [now, setNow] = useState(since)
  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running, since])
  return now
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
export function PlanProgress({ waiting, startedAt, found, foundAt }: PlanProgressProps) {
  const now = useClock(waiting, startedAt)
  const secondsSince = (moment: number) => Math.max(0, Math.floor((now - moment) / 1000))

  let status = 'Finding truck routes'
  let detail = `Step 1 of 2. Routes usually take ${USUAL_ROUTES_S[0]} to ${USUAL_ROUTES_S[1]} seconds.`
  if (found) {
    status = `Reading the forecast at ${found.checkpoints} checkpoints`
    detail =
      secondsSince(foundAt) >= SLOW_FORECAST_AFTER_S
        ? 'Step 2 of 2. Slower than usual: the weather service has not answered yet.'
        : `Step 2 of 2. ${routesFound(found.routes)}`
  } else if (secondsSince(startedAt) >= SLOW_ROUTES_AFTER_S) {
    detail = 'Step 1 of 2. Slower than usual: the routing service has not answered yet.'
  }

  return (
    <div className="plan-progress">
      {waiting && (
        <>
          {/* One stretch for each step. The first is longer because it takes longer. */}
          <div className="plan-steps" aria-hidden="true">
            <i className={found ? 'done' : 'active'} />
            <i className={found ? 'active' : undefined} />
          </div>
          {/* Not read out: a count that changes every second is noise to a screen reader. */}
          <span className="plan-elapsed" aria-hidden="true">
            {secondsSince(startedAt)} s
          </span>
        </>
      )}
      {/* On the page before it has anything to say: a screen reader announces
          what is put into a status region, not a region that arrives full. */}
      <div className="plan-says" role="status">
        {waiting && (
          <>
            <p className="plan-status">{status}</p>
            <p className="plan-detail">{detail}</p>
          </>
        )}
      </div>
    </div>
  )
}
