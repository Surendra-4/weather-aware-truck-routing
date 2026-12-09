import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHeatmap } from '../api/client'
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
      return await fetchHeatmap(
        {
          start: plan.heatmap.start,
          hours: 48,
          load_lb: plan.trip.load_lb,
          points: plan.heatmap.points,
        },
        attemptController.signal,
      )
    } catch (error) {
      const lost = error instanceof ApiError && error.code === 'network_error'
      if (signal.aborted || !lost || attempt >= ATTEMPTS) throw error
    } finally {
      clearTimeout(timer)
      signal.removeEventListener('abort', stop)
    }
  }
}

/**
 * The heatmap for the current plan. Its state is independent of the plan's:
 * if it fails, the routes stay on screen and `retry` asks again.
 */
export function useHeatmap(plan: TripPlan | null) {
  const [data, setData] = useState<HeatmapResponse | null>(null)
  const [error, setError] = useState<Error | null>(null)
  // Counts requests, so an answer for an earlier plan or attempt is ignored.
  const requestId = useRef(0)

  const load = useCallback((activePlan: TripPlan, id: number) => {
    const controller = new AbortController()
    fetchHeatmapWithRetry(activePlan, controller.signal)
      .then((result) => {
        if (requestId.current === id) setData(result)
      })
      .catch((failure: Error) => {
        if (requestId.current === id && !controller.signal.aborted) setError(failure)
      })
    return controller
  }, [])

  const retry = useCallback(() => {
    if (!plan) return
    requestId.current += 1
    setError(null)
    load(plan, requestId.current)
  }, [load, plan])

  useEffect(() => {
    requestId.current += 1
    setData(null)
    setError(null)
    if (!plan) return
    const controller = load(plan, requestId.current)
    return () => controller.abort()
  }, [load, plan])

  return { data, error, retry }
}
