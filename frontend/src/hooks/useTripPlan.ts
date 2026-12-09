import { useCallback, useEffect, useRef, useState } from 'react'
import { NETWORK_MESSAGE, isAbortError, planTrip } from '../api/client'
import { ApiError, type PlanRequest, type TripPlan } from '../api/types'

export type PlanStatus = 'idle' | 'loading' | 'ready' | 'error'

/** The longest the page waits before a provider is asked again by itself. */
const MAX_AUTO_RETRY_WAIT_S = 60
/** A plan normally takes 5 to 35 seconds. Past this the request is treated as lost. */
export const PLAN_TIMEOUT_MS = 90_000

interface PlanState {
  status: PlanStatus
  plan: TripPlan | null
  error: ApiError | null
  /** Seconds until the request is sent again by itself, or null. */
  retryIn: number | null
}

const idle: PlanState = { status: 'idle', plan: null, error: null, retryIn: null }

/**
 * The trip plan and the state of the request for it.
 *
 * A new submit cancels the request in flight. When the server says when to try
 * again (a busy provider), the page counts down and retries once by itself; if
 * that fails too, the error stays with a Retry button. `retry` sends the last
 * request again without the driver retyping anything.
 */
export function useTripPlan() {
  const [state, setState] = useState<PlanState>(idle)
  const inFlight = useRef<AbortController | null>(null)
  const lastRequest = useRef<PlanRequest | null>(null)

  const send = useCallback(async (request: PlanRequest, automatic: boolean) => {
    inFlight.current?.abort()
    const controller = new AbortController()
    inFlight.current = controller
    lastRequest.current = request
    setState({ status: 'loading', plan: null, error: null, retryIn: null })

    let timedOut = false
    const timeout = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, PLAN_TIMEOUT_MS)
    try {
      const plan = await planTrip(request, controller.signal)
      if (inFlight.current === controller) {
        setState({ status: 'ready', plan, error: null, retryIn: null })
      }
    } catch (failure) {
      // Cancelled by a newer submit: that request owns the state now.
      if (inFlight.current !== controller || (isAbortError(failure) && !timedOut)) return
      const error =
        failure instanceof ApiError ? failure : new ApiError('network_error', NETWORK_MESSAGE)
      // Only the first failure of a request starts a countdown, so the page
      // retries by itself once and then leaves it to the driver.
      const wait =
        !automatic && error.retryAfterS ? Math.min(MAX_AUTO_RETRY_WAIT_S, error.retryAfterS) : null
      setState({ status: 'error', plan: null, error, retryIn: wait })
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

  useEffect(() => () => inFlight.current?.abort(), [])

  const submit = useCallback((request: PlanRequest) => void send(request, false), [send])
  const retry = useCallback(() => {
    if (lastRequest.current) void send(lastRequest.current, false)
  }, [send])

  return { ...state, submit, retry }
}
