import {
  ApiError,
  type ApiErrorBody,
  type HeatmapGrid,
  type HeatmapResponse,
  type PlanRequest,
  type SuggestResponse,
  type TripPlan,
} from './types'

/** Shown when no answer came back at all. Every other message is written by the server. */
export const NETWORK_MESSAGE = 'Could not reach the server. Check your connection and try again.'

/** True for the error `fetch` throws when its AbortSignal fires. */
export function isAbortError(error: unknown): boolean {
  // Checked by name: not every environment makes a DOMException an instance of Error.
  return (
    typeof error === 'object' && error !== null && 'name' in error && error.name === 'AbortError'
  )
}

/**
 * Call the API and return the parsed body.
 *
 * Throws `ApiError` for an error answer (with the server's code, message,
 * details and retry time) and for no answer at all (code `network_error`).
 * An aborted request rethrows the abort, so callers can tell it apart.
 */
async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = init.body ? { 'Content-Type': 'application/json' } : undefined
  let response: Response
  let body: unknown
  try {
    response = await fetch(url, { ...init, headers })
    body = await response.json().catch((error: unknown) => {
      if (isAbortError(error)) throw error
      return null
    })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw new ApiError('network_error', NETWORK_MESSAGE)
  }
  if (response.ok) return body as T
  const failure = (body as ApiErrorBody | null)?.error
  if (!failure) throw new ApiError(`http_${response.status}`, NETWORK_MESSAGE)
  throw new ApiError(
    failure.code,
    failure.message,
    failure.retry_after_s ?? null,
    failure.details ?? {},
  )
}

export function planTrip(input: PlanRequest, signal?: AbortSignal): Promise<TripPlan> {
  return request('/api/plan', { method: 'POST', body: JSON.stringify(input), signal })
}

export function fetchSuggestions(query: string, signal?: AbortSignal): Promise<SuggestResponse> {
  return request(`/api/geocode/suggest?q=${encodeURIComponent(query)}`, { signal })
}

/** The heatmap for a plan's grid. `load_lb` matters because the load rules apply to it too. */
export function fetchHeatmap(
  grid: HeatmapGrid,
  loadLb: number,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  const body = { start: grid.start, hours: grid.hours, load_lb: loadLb, points: grid.points }
  return request('/api/heatmap', { method: 'POST', body: JSON.stringify(body), signal })
}

export function health(signal?: AbortSignal): Promise<{ status: string; time: string }> {
  return request('/api/health', { signal })
}
