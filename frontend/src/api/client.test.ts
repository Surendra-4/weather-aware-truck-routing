import { afterEach, expect, it, vi } from 'vitest'
import found from '../../e2e/fixtures/routes.json'
import {
  NETWORK_MESSAGE,
  fetchHeatmap,
  fetchSuggestions,
  isAbortError,
  planTrip,
  prepareRoutes,
} from './client'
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

/** A streamed answer whose body arrives in the given pieces, or breaks off with `failure`. */
function stream(pieces: string[], failure?: unknown): Response {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const piece of pieces) controller.enqueue(encoder.encode(piece))
      if (failure) controller.error(failure)
      else controller.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } })
}

const routesLine = `${JSON.stringify({ event: 'routes', ...found })}\n`
const planLine = `${JSON.stringify({ event: 'plan', plan: { routes: [] }, timing: 'x' })}\n`

afterEach(() => vi.unstubAllGlobals())

it('posts the plan request as JSON and returns the parsed plan', async () => {
  const fetchMock = vi.fn().mockResolvedValue(answer(200, { routes: [] }))
  vi.stubGlobal('fetch', fetchMock)

  await expect(planTrip(request)).resolves.toEqual({ routes: [] })

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/plan')
  expect(init.method).toBe('POST')
  // A stream is asked for first; one JSON document is still understood.
  expect(init.headers).toEqual({
    'Content-Type': 'application/json',
    Accept: 'application/x-ndjson, application/json',
  })
  expect(JSON.parse(init.body)).toEqual(request)
})

it('hands over the routes of a streamed plan as soon as they arrive, then returns the plan', async () => {
  // The pieces do not end where the lines end, as on a real connection.
  const half = Math.floor(routesLine.length / 2)
  const pieces = [routesLine.slice(0, half), routesLine.slice(half) + planLine.slice(0, 9)]
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(stream([...pieces, planLine.slice(9)])))
  const onRoutes = vi.fn()

  const plan = await planTrip(request, undefined, onRoutes)

  expect(plan).toEqual({ routes: [] })
  expect(onRoutes).toHaveBeenCalledTimes(1)
  expect(onRoutes.mock.calls[0][0]).toMatchObject({
    checkpoints: found.checkpoints,
    forecast_start: found.forecast_start,
  })
  expect(onRoutes.mock.calls[0][0].routes.map((route: { id: string }) => route.id)).toEqual([
    'A',
    'B',
    'C',
  ])
})

it('reads a streamed plan whose last line has no line break', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(stream([routesLine, planLine.trimEnd()])))

  await expect(planTrip(request)).resolves.toEqual({ routes: [] })
})

it('turns the error line of a streamed plan into the same ApiError as an error answer', async () => {
  const error = {
    code: 'weather_rate_limited',
    message: 'The weather service is busy. Please try again shortly.',
    details: {},
    retry_after_s: 42,
  }
  const errorLine = `${JSON.stringify({ event: 'error', error })}\n`
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(stream([routesLine, errorLine])))
  const onRoutes = vi.fn()

  const failure = await planTrip(request, undefined, onRoutes).catch((thrown: unknown) => thrown)

  expect(onRoutes).toHaveBeenCalledTimes(1)
  expect(failure).toBeInstanceOf(ApiError)
  expect(failure).toMatchObject({ code: 'weather_rate_limited', retryAfterS: 42 })
})

it.each([
  ['ends before the plan', [routesLine]],
  ['is cut off in the middle of a line', [routesLine, planLine.slice(0, 20)]],
])('reports a stream that %s as an unreachable server', async (_, pieces) => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(stream(pieces)))

  await expect(planTrip(request)).rejects.toMatchObject({
    code: 'network_error',
    message: NETWORK_MESSAGE,
  })
})

it('reports a connection that drops during the stream as an unreachable server', async () => {
  const dropped = stream([routesLine], new TypeError('network error'))
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(dropped))

  await expect(planTrip(request)).rejects.toMatchObject({ code: 'network_error' })
})

it('lets a stream that is aborted surface as an abort', async () => {
  const aborted = stream([routesLine], new DOMException('Aborted', 'AbortError'))
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(aborted))

  const failure = await planTrip(request).catch((thrown: unknown) => thrown)

  expect(isAbortError(failure)).toBe(true)
})

it('asks for the routes of a trip ahead of its plan, and expects nothing back', async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
  vi.stubGlobal('fetch', fetchMock)

  await expect(prepareRoutes(request)).resolves.toBeNull()

  const [url, init] = fetchMock.mock.calls[0]
  expect(url).toBe('/api/plan/prepare')
  expect(init.method).toBe('POST')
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

it('treats a 200 that is not JSON as an unreachable server, not as an empty plan', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(answer(200, '<html>a proxy page</html>')))

  await expect(planTrip(request)).rejects.toMatchObject({
    code: 'network_error',
    message: NETWORK_MESSAGE,
  })
})

it('does not blame the network for a failure in what the page does with the routes', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(stream([routesLine, planLine])))
  const bug = new Error('a bug in the page')

  const failure = await planTrip(request, undefined, () => {
    throw bug
  }).catch((thrown: unknown) => thrown)

  expect(failure).toBe(bug)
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
  expect(init.headers).toEqual({})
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
