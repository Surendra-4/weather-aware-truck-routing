import {
  ApiError,
  type ApiErrorBody,
  type HeatmapGrid,
  type HeatmapResponse,
  type PlanRequest,
  type RoutesFound,
  type SuggestResponse,
  type TripPlan,
} from './types'

/** Shown when no answer came back at all. Every other message is written by the server. */
export const NETWORK_MESSAGE = 'Could not reach the server. Check your connection and try again.'

/** The answer type that makes the server send a plan in lines, as each is ready. */
const STREAM_TYPE = 'application/x-ndjson'

/** A line of a streamed plan. */
type PlanEvent =
  | ({ event: 'routes' } & RoutesFound)
  | { event: 'plan'; plan: TripPlan }
  | ({ event: 'error' } & ApiErrorBody)

/** True for the error `fetch` throws when its AbortSignal fires. */
export function isAbortError(error: unknown): boolean {
  // Checked by name: not every environment makes a DOMException an instance of Error.
  return (
    typeof error === 'object' && error !== null && 'name' in error && error.name === 'AbortError'
  )
}

/** The error for no answer at all: nothing came back, or what came back was not this API's. */
export const networkError = () => new ApiError('network_error', NETWORK_MESSAGE)

/** The `ApiError` for an error envelope, or for an answer that has none. */
function failure(body: unknown, status: number): ApiError {
  const error = (body as ApiErrorBody | null)?.error
  if (!error) return new ApiError(`http_${status}`, NETWORK_MESSAGE)
  return new ApiError(error.code, error.message, error.retry_after_s ?? null, error.details ?? {})
}

/** Send a request. A body is sent as JSON. No answer at all is `network_error`. */
async function send(url: string, init: RequestInit, accept?: string): Promise<Response> {
  const headers: Record<string, string> = {}
  if (init.body) headers['Content-Type'] = 'application/json'
  if (accept) headers.Accept = accept
  try {
    return await fetch(url, { ...init, headers })
  } catch (error) {
    if (isAbortError(error)) throw error
    throw networkError()
  }
}

/**
 * Return the parsed body of an answer.
 *
 * Throws `ApiError` for an error answer, with the server's code, message,
 * details and retry time. An aborted request rethrows the abort, so callers
 * can tell it apart.
 */
async function parsed<T>(response: Response): Promise<T> {
  let body: unknown
  try {
    body = await response.json()
  } catch (error) {
    if (isAbortError(error)) throw error
    body = null
  }
  if (!response.ok) throw failure(body, response.status)
  // Only "no content" may come without a body. Anything else that cannot be
  // read as JSON was not written by this API.
  if (body === null && response.status !== 204) throw networkError()
  return body as T
}

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  return parsed(await send(url, init))
}

/** Yield each line of a streamed answer, parsed, as it arrives. */
async function* jsonLines(body: ReadableStream<Uint8Array>): AsyncGenerator<unknown> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  for (;;) {
    const { done, value } = await reader.read()
    pending += decoder.decode(value, { stream: !done })
    const lines = pending.split('\n')
    // The last piece is a line still on its way, or empty.
    pending = done ? '' : lines.pop()!
    for (const line of lines) if (line.trim()) yield JSON.parse(line)
    if (done) return
  }
}

/**
 * Plan a trip. `onRoutes` is called with the routes as soon as the routing
 * service has found them, while their weather is still being read.
 *
 * The server sends the plan in two lines. An answer that is one JSON document
 * (every error before the routes are found, or a server that does not stream)
 * is read as one.
 */
export async function planTrip(
  input: PlanRequest,
  signal?: AbortSignal,
  onRoutes?: (found: RoutesFound) => void,
): Promise<TripPlan> {
  const init = { method: 'POST', body: JSON.stringify(input), signal }
  const response = await send('/api/plan', init, `${STREAM_TYPE}, application/json`)
  const streamed = response.headers.get('Content-Type')?.startsWith(STREAM_TYPE)
  if (!response.ok || !streamed || !response.body) return parsed(response)
  const lines = jsonLines(response.body)
  for (;;) {
    let next: IteratorResult<unknown>
    try {
      next = await lines.next()
    } catch (error) {
      if (isAbortError(error)) throw error
      // The connection dropped part-way, or a line was cut short.
      throw networkError()
    }
    // The stream ended without the plan.
    if (next.done) throw networkError()
    const event = next.value as PlanEvent
    if (event.event === 'routes') onRoutes?.(event)
    else if (event.event === 'plan') return event.plan
    else if (event.event === 'error') throw failure(event, response.status)
  }
}

/**
 * Ask the server to find a trip's routes ahead of its plan. The routing service
 * is most of the wait, and the plan that follows starts from what this found.
 */
export function prepareRoutes(input: PlanRequest): Promise<null> {
  return request('/api/plan/prepare', { method: 'POST', body: JSON.stringify(input) })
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
