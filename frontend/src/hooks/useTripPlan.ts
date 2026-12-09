import { useCallback, useEffect, useRef, useState } from 'react'
import { NETWORK_MESSAGE, isAbortError, planTrip, prepareRoutes } from '../api/client'
import { ApiError, type PlanRequest, type RoutesFound, type TripPlan } from '../api/types'

type PlanStatus = 'idle' | 'loading' | 'ready' | 'error'

/** The longest the page waits before a provider is asked again by itself. */
const MAX_AUTO_RETRY_WAIT_S = 60
/** A plan normally takes 1 to 35 seconds. Past this the request is treated as lost. */
const PLAN_TIMEOUT_MS = 90_000
/** How long the form must rest before its trip's routes are asked for ahead of the plan. */
export const PREPARE_DELAY_MS = 800
/**
 * The longest a plan waits for routes that are already being found. Past it
 * the plan is asked for anyway, and the server finds the routes for it.
 */
export const PREPARE_WAIT_MS = 20_000

interface PlanState {
  status: PlanStatus
  plan: TripPlan | null
  error: ApiError | null
  /** Seconds until the request is sent again by itself, or null. */
  retryIn: number | null
  /** The trip being planned, while it is being planned. */
  request: PlanRequest | null
  /** When the wait began, in milliseconds since the epoch. */
  startedAt: number
  /** The routes of the plan in the making, once the routing service has found them. */
  found: RoutesFound | null
  /** When they were found, in milliseconds since the epoch. */
  foundAt: number
}

const idle: PlanState = {
  status: 'idle',
  plan: null,
  error: null,
  retryIn: null,
  request: null,
  startedAt: 0,
  found: null,
  foundAt: 0,
}

/**
 * What decides which routes the server finds: the two places, the departure
 * hour and the load. The server keeps routes under the same four things, so a
 * trip is prepared again only when one of them changes.
 */
function routeKey({ origin, destination, depart_at, load_lb }: PlanRequest): string {
  const place = (lat: number, lon: number) => `${lat.toFixed(4)},${lon.toFixed(4)}`
  const hour = Math.floor(Date.parse(depart_at) / 3_600_000)
  return [
    place(origin.lat, origin.lon),
    place(destination.lat, destination.lon),
    hour,
    load_lb,
  ].join(':')
}

/**
 * The trip plan and the state of the request for it.
 *
 * A new submit cancels the request in flight. While a plan loads, `found`
 * holds its routes as soon as they are known. When the server says when to try
 * again (a busy provider), the page counts down and retries once by itself; if
 * that fails too, the error stays with a Retry button. `retry` sends the last
 * request again without the driver retyping anything.
 *
 * `prepare` is for the form: given the trip it currently holds, it asks the
 * server to start finding the routes, so that most of the wait is over by the
 * time the plan is asked for.
 */
export function useTripPlan() {
  const [state, setState] = useState<PlanState>(idle)
  const inFlight = useRef<AbortController | null>(null)
  const lastRequest = useRef<PlanRequest | null>(null)
  // The trip whose routes were last asked for, and the answer to wait for.
  const prepared = useRef<{ key: string; done: Promise<unknown> } | null>(null)
  const prepareTimer = useRef<ReturnType<typeof setTimeout>>(undefined)

  const send = useCallback(async (request: PlanRequest, automatic: boolean) => {
    inFlight.current?.abort()
    const controller = new AbortController()
    inFlight.current = controller
    lastRequest.current = request
    setState({ ...idle, status: 'loading', request, startedAt: Date.now() })

    // The plan finds the routes itself from here on.
    clearTimeout(prepareTimer.current)
    const key = routeKey(request)
    const ahead = prepared.current?.key === key ? prepared.current.done : null
    prepared.current = { key, done: ahead ?? Promise.resolve() }

    let timedOut = false
    const timeout = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, PLAN_TIMEOUT_MS)
    try {
      // Routes already being found are waited for, not asked for a second
      // time. The wait has a limit, so a request that hangs cannot hold the plan up.
      if (ahead) {
        await Promise.race([ahead, new Promise((resolve) => setTimeout(resolve, PREPARE_WAIT_MS))])
      }
      const plan = await planTrip(request, controller.signal, (found) => {
        if (inFlight.current !== controller) return
        setState((current) => ({ ...current, found, foundAt: Date.now() }))
      })
      if (inFlight.current === controller) setState({ ...idle, status: 'ready', plan })
    } catch (failure) {
      // Cancelled by a newer submit: that request owns the state now.
      if (inFlight.current !== controller || (isAbortError(failure) && !timedOut)) return
      const error =
        failure instanceof ApiError ? failure : new ApiError('network_error', NETWORK_MESSAGE)
      // Only the first failure of a request starts a countdown, so the page
      // retries by itself once and then leaves it to the driver.
      const wait =
        !automatic && error.retryAfterS ? Math.min(MAX_AUTO_RETRY_WAIT_S, error.retryAfterS) : null
      setState({ ...idle, status: 'error', error, retryIn: wait })
    } finally {
      clearTimeout(timeout)
    }
  }, [])

  // The countdown: one tick a second, then the same request goes out again.
  const { retryIn } = state
  useEffect(() => {
    if (retryIn === null) return
    const tick = setTimeout(() => {
      if (retryIn > 1) setState((current) => ({ ...current, retryIn: retryIn - 1 }))
      else if (lastRequest.current) void send(lastRequest.current, true)
    }, 1000)
    return () => clearTimeout(tick)
  }, [retryIn, send])

  useEffect(
    () => () => {
      inFlight.current?.abort()
      clearTimeout(prepareTimer.current)
    },
    [],
  )

  const submit = useCallback((request: PlanRequest) => void send(request, false), [send])
  const retry = useCallback(() => {
    if (lastRequest.current) void send(lastRequest.current, false)
  }, [send])

  const prepare = useCallback((request: PlanRequest | null) => {
    clearTimeout(prepareTimer.current)
    if (!request) return
    const key = routeKey(request)
    if (prepared.current?.key === key) return
    // Not on every keystroke: the form has to rest first.
    prepareTimer.current = setTimeout(() => {
      // A failure here is not the driver's concern. The plan will report it if it lasts.
      prepared.current = { key, done: prepareRoutes(request).catch(() => undefined) }
    }, PREPARE_DELAY_MS)
  }, [])

  return { ...state, submit, retry, prepare }
}
