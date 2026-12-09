import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import routes from '../../e2e/fixtures/routes.json'
import { NETWORK_MESSAGE, planTrip, prepareRoutes } from '../api/client'
import { ApiError, type PlanRequest, type RoutesFound, type TripPlan } from '../api/types'
import { PREPARE_DELAY_MS, PREPARE_WAIT_MS, useTripPlan } from './useTripPlan'

vi.mock('../api/client', async (original) => ({
  ...(await original<typeof import('../api/client')>()),
  planTrip: vi.fn(),
  prepareRoutes: vi.fn(),
}))

const fixture = plan as unknown as TripPlan
const found = routes as unknown as RoutesFound
const request: PlanRequest = { ...fixture.trip }
const mocked = vi.mocked(planTrip)
const prepared = vi.mocked(prepareRoutes)
const busy = (seconds: number) =>
  new ApiError('weather_rate_limited', 'The weather service is busy.', seconds)

/** A promise and the function that settles it, for an answer the test sends when it chooses. */
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((settle) => (resolve = settle))
  return { promise, resolve }
}

beforeEach(() => {
  mocked.mockReset()
  prepared.mockReset()
  prepared.mockResolvedValue(null)
})
afterEach(() => vi.useRealTimers())

it('goes from idle to loading to ready', async () => {
  mocked.mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())
  expect(result.current.status).toBe('idle')

  act(() => result.current.submit(request))
  expect(result.current.status).toBe('loading')

  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(result.current.plan).toBe(fixture)
  expect(result.current.error).toBeNull()
})

it('keeps the error and offers retry with the same request', async () => {
  mocked
    .mockRejectedValueOnce(
      new ApiError('routing_unavailable', 'The routing service is unavailable.'),
    )
    .mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await waitFor(() => expect(result.current.status).toBe('error'))
  expect(result.current.error?.code).toBe('routing_unavailable')
  expect(result.current.retryIn).toBeNull()

  act(() => result.current.retry())
  await waitFor(() => expect(result.current.status).toBe('ready'))
  expect(mocked.mock.calls[1][0]).toBe(request)
})

it('counts down and retries once by itself when the server says when to try again', async () => {
  vi.useFakeTimers()
  mocked.mockRejectedValueOnce(busy(3)).mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(result.current.retryIn).toBe(3)

  // One act per second: each tick is scheduled once the previous one has rendered.
  await act(() => vi.advanceTimersByTimeAsync(1000))
  expect(result.current.retryIn).toBe(2)
  await act(() => vi.advanceTimersByTimeAsync(1000))
  expect(result.current.retryIn).toBe(1)
  await act(() => vi.advanceTimersByTimeAsync(1000))

  expect(mocked).toHaveBeenCalledTimes(2)
  expect(result.current.status).toBe('ready')
})

it('does not retry by itself a second time', async () => {
  vi.useFakeTimers()
  mocked.mockRejectedValueOnce(busy(1)).mockRejectedValueOnce(busy(1))
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(1000))
  await act(() => vi.advanceTimersByTimeAsync(5000))

  expect(mocked).toHaveBeenCalledTimes(2)
  expect(result.current.status).toBe('error')
  expect(result.current.retryIn).toBeNull()
})

it('never waits longer than a minute before retrying', async () => {
  vi.useFakeTimers()
  mocked.mockRejectedValueOnce(busy(600)).mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(0))

  expect(result.current.retryIn).toBe(60)
})

it('lets a newer submit replace the one in flight', async () => {
  let rejectFirst: (reason: unknown) => void = () => {}
  mocked
    .mockImplementationOnce(
      (_request, signal) =>
        new Promise((_resolve, reject) => {
          rejectFirst = reject
          signal?.addEventListener('abort', () =>
            reject(new DOMException('The operation was aborted.', 'AbortError')),
          )
        }),
    )
    .mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  const firstSignal = mocked.mock.calls[0][1]!
  act(() => result.current.submit({ ...request, load_lb: 1 }))

  expect(firstSignal.aborted).toBe(true)
  await waitFor(() => expect(result.current.status).toBe('ready'))
  // A late failure of the replaced request changes nothing.
  await act(async () => rejectFirst(new ApiError('internal_error', 'late')))
  expect(result.current.status).toBe('ready')
  expect(result.current.error).toBeNull()
})

it('reports an unexpected failure as an unreachable server', async () => {
  mocked.mockRejectedValueOnce(new TypeError('boom'))
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))

  await waitFor(() => expect(result.current.status).toBe('error'))
  expect(result.current.error).toMatchObject({ code: 'network_error', message: NETWORK_MESSAGE })
})

// ---- the wait itself ----

it('shows the routes of a plan in the making, and drops them when the plan arrives', async () => {
  const answer = deferred<TripPlan>()
  let handOver!: (found: RoutesFound) => void
  mocked.mockImplementationOnce((_request, _signal, onRoutes) => {
    handOver = onRoutes!
    return answer.promise
  })
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await waitFor(() => expect(mocked).toHaveBeenCalled())
  expect(result.current.found).toBeNull()
  expect(result.current.startedAt).toBeGreaterThan(0)

  act(() => handOver(found))
  expect(result.current.status).toBe('loading')
  expect(result.current.found).toBe(found)

  await act(async () => answer.resolve(fixture))
  expect(result.current.status).toBe('ready')
  expect(result.current.found).toBeNull()
})

it('drops the routes it was showing when the plan fails after them', async () => {
  mocked.mockImplementationOnce(async (_request, _signal, onRoutes) => {
    onRoutes!(found)
    throw new ApiError('weather_unavailable', 'The weather service is unavailable right now.')
  })
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))

  await waitFor(() => expect(result.current.status).toBe('error'))
  expect(result.current.found).toBeNull()
})

it('ignores routes handed over by a request that a newer submit replaced', async () => {
  const handOvers: ((found: RoutesFound) => void)[] = []
  mocked.mockImplementation((_request, _signal, onRoutes) => {
    handOvers.push(onRoutes!)
    return new Promise(() => undefined)
  })
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.submit(request))
  await waitFor(() => expect(handOvers).toHaveLength(1))
  act(() => result.current.submit({ ...request, load_lb: 1 }))
  await waitFor(() => expect(handOvers).toHaveLength(2))
  act(() => handOvers[0](found))

  expect(result.current.found).toBeNull()
})

// ---- finding the routes ahead of the plan ----

it("asks for a trip's routes once the form has rested, and not on every change", async () => {
  vi.useFakeTimers()
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare({ ...request, load_lb: 4 }))
  act(() => result.current.prepare({ ...request, load_lb: 42 }))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS - 1))
  expect(prepared).not.toHaveBeenCalled()

  await act(() => vi.advanceTimersByTimeAsync(1))
  expect(prepared).toHaveBeenCalledTimes(1)
  expect(prepared.mock.calls[0][0]).toMatchObject({ load_lb: 42 })
})

it('does not ask again for a trip whose routes cannot have changed', async () => {
  vi.useFakeTimers()
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))
  // Another sampling interval, and a departure 20 minutes later in the same hour.
  const later = new Date(Date.parse(request.depart_at) + 20 * 60_000).toISOString()
  act(() => result.current.prepare({ ...request, interval_mi: 50, depart_at: later }))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))

  expect(prepared).toHaveBeenCalledTimes(1)
})

it.each([
  ['load', { load_lb: 20_000 }],
  ['departure hour', { depart_at: '2026-12-09T03:00:00Z' }],
  ['destination', { destination: { label: 'Boulder, CO', lat: 40.015, lon: -105.2705 } }],
])('asks again when the %s changes', async (_, change) => {
  vi.useFakeTimers()
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))
  act(() => result.current.prepare({ ...request, ...change }))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))

  expect(prepared).toHaveBeenCalledTimes(2)
})

it('asks for nothing while the form holds no whole trip', async () => {
  vi.useFakeTimers()
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  act(() => result.current.prepare(null))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))

  expect(prepared).not.toHaveBeenCalled()
})

it('waits for routes already being found before asking for the plan', async () => {
  vi.useFakeTimers()
  const routesFound = deferred<null>()
  prepared.mockReturnValueOnce(routesFound.promise)
  mocked.mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))
  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(0))
  // The wait is on screen, but the routing service is not asked a second time.
  expect(result.current.status).toBe('loading')
  expect(mocked).not.toHaveBeenCalled()

  await act(async () => routesFound.resolve(null))
  expect(mocked).toHaveBeenCalledTimes(1)
  expect(result.current.status).toBe('ready')
})

it('stops waiting for routes that are being found when they take too long', async () => {
  vi.useFakeTimers()
  prepared.mockReturnValueOnce(new Promise(() => undefined))
  mocked.mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))
  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_WAIT_MS - 1))
  expect(mocked).not.toHaveBeenCalled()

  await act(() => vi.advanceTimersByTimeAsync(1))
  expect(mocked).toHaveBeenCalledTimes(1)
  expect(result.current.status).toBe('ready')
})

it('plans all the same when finding the routes ahead failed', async () => {
  vi.useFakeTimers()
  prepared.mockRejectedValueOnce(new ApiError('routing_unavailable', 'Unavailable.'))
  mocked.mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS))
  act(() => result.current.submit(request))
  await act(() => vi.advanceTimersByTimeAsync(0))

  expect(result.current.status).toBe('ready')
})

it('does not look for routes ahead of a plan that is already being made', async () => {
  vi.useFakeTimers()
  mocked.mockResolvedValueOnce(fixture)
  const { result } = renderHook(() => useTripPlan())

  // The form reports its trip, and the driver presses "Plan trip" before it has rested.
  act(() => result.current.prepare(request))
  act(() => result.current.submit(request))
  act(() => result.current.prepare(request))
  await act(() => vi.advanceTimersByTimeAsync(PREPARE_DELAY_MS * 2))

  expect(prepared).not.toHaveBeenCalled()
  expect(mocked).toHaveBeenCalledTimes(1)
})
