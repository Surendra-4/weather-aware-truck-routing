import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import { NETWORK_MESSAGE, planTrip } from '../api/client'
import { ApiError, type PlanRequest, type TripPlan } from '../api/types'
import { useTripPlan } from './useTripPlan'

vi.mock('../api/client', async (original) => ({
  ...(await original<typeof import('../api/client')>()),
  planTrip: vi.fn(),
}))

const fixture = plan as unknown as TripPlan
const request: PlanRequest = { ...fixture.trip }
const mocked = vi.mocked(planTrip)
const busy = (seconds: number) =>
  new ApiError('weather_rate_limited', 'The weather service is busy.', seconds)

beforeEach(() => mocked.mockReset())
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
