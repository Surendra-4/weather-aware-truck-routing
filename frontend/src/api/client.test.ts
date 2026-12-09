import { afterEach, expect, it, vi } from 'vitest'
import { NETWORK_MESSAGE, fetchHeatmap, fetchSuggestions, isAbortError, planTrip } from './client'
import { ApiError, type PlanRequest } from './types'

const request: PlanRequest = {
  origin: { label: 'Chicago, IL', lat: 41.8756, lon: -87.6244 },
  destination: { label: 'Denver, CO', lat: 39.7392, lon: -104.9849 },
  depart_at: '2026-12-08T14:00:00-06:00',
  load_lb: 42000,
  interval_mi: 25,
}

function answer(status: number, body: unknown): Response {
  return new Response(typeof body === 'string' ? body : JSON.stringify(body), { status })
}

afterEach(() => vi.unstubAllGlobals())

it('posts the plan request as JSON and returns the parsed plan', async () => {
  const fetchMock = vi.fn().mockResolvedValue(answer(200, { routes: [] }))
  vi.stubGlobal('fetch', fetchMock)

  await expect(planTrip(request)).resolves.toEqual({ routes: [] })

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/plan')
  expect(init.method).toBe('POST')
  expect(init.headers).toEqual({ 'Content-Type': 'application/json' })
  expect(JSON.parse(init.body)).toEqual(request)
})

it('turns an error answer into an ApiError with the server code, message, details and retry time', async () => {
  const body = {
    error: {
      code: 'weather_rate_limited',
      message: 'The weather service is busy. Please try again shortly.',
      details: {},
      retry_after_s: 29,
    },
  }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(answer(503, body)))

  const failure = await planTrip(request).catch((error: unknown) => error)

  expect(failure).toBeInstanceOf(ApiError)
  expect(failure).toMatchObject({
    code: 'weather_rate_limited',
    message: 'The weather service is busy. Please try again shortly.',
    retryAfterS: 29,
    details: {},
  })
})

it('keeps the field messages of an invalid request', async () => {
  const body = {
    error: {
      code: 'invalid_request',
      message: 'Please check the highlighted fields.',
      details: { load_lb: 'Load weight must be a whole number from 0 to 80,000 lb.' },
      retry_after_s: null,
    },
  }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(answer(400, body)))

  await expect(planTrip(request)).rejects.toMatchObject({
    code: 'invalid_request',
    retryAfterS: null,
    details: { load_lb: 'Load weight must be a whole number from 0 to 80,000 lb.' },
  })
})

it('reports no answer at all as a network error with its own message', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

  await expect(planTrip(request)).rejects.toMatchObject({
    code: 'network_error',
    message: NETWORK_MESSAGE,
  })
})

it('treats an error page that is not from the API as an unreachable server', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(answer(403, '<html>Checkpoint</html>')))

  await expect(planTrip(request)).rejects.toMatchObject({
    code: 'http_403',
    message: NETWORK_MESSAGE,
  })
})

it('lets an aborted request surface as an abort, not as a network error', async () => {
  const abort = new DOMException('The operation was aborted.', 'AbortError')
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abort))

  const failure = await planTrip(request).catch((error: unknown) => error)

  expect(isAbortError(failure)).toBe(true)
  expect(failure).not.toBeInstanceOf(ApiError)
})

it('asks for suggestions with the query encoded and no body', async () => {
  const fetchMock = vi.fn().mockResolvedValue(answer(200, { query: 'st. louis', results: [] }))
  vi.stubGlobal('fetch', fetchMock)

  await fetchSuggestions('st. louis & co')

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/geocode/suggest?q=st.%20louis%20%26%20co')
  expect(init.headers).toBeUndefined()
})

it('asks for the heatmap of a plan grid with the load weight', async () => {
  const fetchMock = vi.fn().mockResolvedValue(answer(200, { severity: [] }))
  vi.stubGlobal('fetch', fetchMock)
  const grid = {
    start: '2026-12-08T20:00:00Z',
    hours: 48,
    cell_size_m: 24000,
    points: [[41.875, -87.624]] as [number, number][],
  }

  await fetchHeatmap(grid, 42000)

  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
    start: '2026-12-08T20:00:00Z',
    hours: 48,
    load_lb: 42000,
    points: [[41.875, -87.624]],
  })
})
