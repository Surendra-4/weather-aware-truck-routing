import { useCallback, useEffect, useState } from 'react'
import { fetchHeatmap, isAbortError, networkError } from '../api/client'
import { ApiError, type HeatmapResponse, type TripPlan } from '../api/types'

/** A heatmap answers in about a second. Past this, the request is treated as lost. */
export const HEATMAP_ATTEMPT_TIMEOUT_MS = 12_000
const ATTEMPTS = 2

/**
 * Fetch the heatmap for a plan, trying once more if the request is lost.
 *
 * A request that gets no answer (the connection stalls or drops) is abandoned
 * after HEATMAP_ATTEMPT_TIMEOUT_MS and sent again once. An answer from the API,
 * including an error such as a busy weather service, is never retried here.
 * Aborting `signal` stops everything.
 */
export async function fetchHeatmapWithRetry(
  plan: TripPlan,
  signal: AbortSignal,
): Promise<HeatmapResponse> {
  for (let attempt = 1; ; attempt += 1) {
    const attemptController = new AbortController()
    const stop = () => attemptController.abort()
    signal.addEventListener('abort', stop)
    const timer = setTimeout(stop, HEATMAP_ATTEMPT_TIMEOUT_MS)
    try {
      return await fetchHeatmap(plan.heatmap, plan.trip.load_lb, attemptController.signal)
    } catch (error) {
      // "Lost" covers a network failure and our own timeout, which aborts the attempt.
      const lost =
        isAbortError(error) || (error instanceof ApiError && error.code === 'network_error')
      if (signal.aborted || !lost) throw error
      // Lost for the last time. Our own timeout shows up as an abort, which is
      // not what happened as far as the driver is concerned.
      if (attempt >= ATTEMPTS) throw networkError()
    } finally {
      clearTimeout(timer)
      signal.removeEventListener('abort', stop)
    }
  }
}

interface Outcome {
  plan: TripPlan
  data: HeatmapResponse | null
  error: Error | null
}

/**
 * The heatmap for the current plan. Its state is independent of the plan's:
 * if it fails, the routes stay on screen and `retry` asks again.
 */
export function useHeatmap(plan: TripPlan | null) {
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!plan) return
    const controller = new AbortController()
    fetchHeatmapWithRetry(plan, controller.signal)
      .then((data) => setOutcome({ plan, data, error: null }))
      .catch((error: Error) => {
        if (!controller.signal.aborted) setOutcome({ plan, data: null, error })
      })
    return () => controller.abort()
  }, [plan, attempt])

  const retry = useCallback(() => {
    setOutcome(null)
    setAttempt((count) => count + 1)
  }, [])

  // An outcome for an earlier plan is ignored: this plan's heatmap is still loading.
  const current = outcome !== null && outcome.plan === plan ? outcome : null
  return { data: current?.data ?? null, error: current?.error ?? null, retry }
}
