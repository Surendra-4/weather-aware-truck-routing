import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import { NETWORK_MESSAGE, fetchHeatmap } from '../api/client'
import { ApiError, type HeatmapResponse, type TripPlan } from '../api/types'
import { HEATMAP_ATTEMPT_TIMEOUT_MS, fetchHeatmapWithRetry } from './useHeatmap'

vi.mock('../api/client', async (original) => ({
  ...(await original<typeof import('../api/client')>()),
  fetchHeatmap: vi.fn(),
}))

const fixture = plan as unknown as TripPlan
const answer: HeatmapResponse = { start: fixture.heatmap.start, hours: 48, times: [], severity: [] }
const lost = () => new ApiError('network_error', 'Could not reach the server.')
const aborted = () => new DOMException('The operation was aborted.', 'AbortError')
const mocked = vi.mocked(fetchHeatmap)

beforeEach(() => mocked.mockReset())
afterEach(() => vi.useRealTimers())

it('asks with the plan grid, start hour and load', async () => {
  mocked.mockResolvedValueOnce(answer)

  await expect(fetchHeatmapWithRetry(fixture, new AbortController().signal)).resolves.toBe(answer)

  expect(mocked).toHaveBeenCalledTimes(1)
  expect(mocked.mock.calls[0][0]).toBe(fixture.heatmap)
  expect(mocked.mock.calls[0][1]).toBe(fixture.trip.load_lb)
})

it('tries once more when the request is lost', async () => {
  mocked.mockRejectedValueOnce(lost()).mockResolvedValueOnce(answer)

  await expect(fetchHeatmapWithRetry(fixture, new AbortController().signal)).resolves.toBe(answer)
  expect(mocked).toHaveBeenCalledTimes(2)
})

it('gives up after the second lost request', async () => {
  mocked.mockRejectedValueOnce(lost()).mockRejectedValueOnce(lost())

  await expect(fetchHeatmapWithRetry(fixture, new AbortController().signal)).rejects.toMatchObject({
    code: 'network_error',
  })
  expect(mocked).toHaveBeenCalledTimes(2)
})

it('does not repeat a request the API answered with an error', async () => {
  mocked.mockRejectedValueOnce(
    new ApiError('weather_rate_limited', 'The weather service is busy.', 29),
  )

  await expect(fetchHeatmapWithRetry(fixture, new AbortController().signal)).rejects.toMatchObject({
    code: 'weather_rate_limited',
  })
  expect(mocked).toHaveBeenCalledTimes(1)
})

it('abandons a request that gets no answer and sends it again', async () => {
  vi.useFakeTimers()
  // The first request never answers until it is aborted, like a stalled connection.
  mocked
    .mockImplementationOnce(
      (_grid, _load, signal) =>
        new Promise((_resolve, reject) => {
          signal?.addEventListener('abort', () => reject(aborted()))
        }),
    )
    .mockResolvedValueOnce(answer)

  const result = fetchHeatmapWithRetry(fixture, new AbortController().signal)
  await vi.advanceTimersByTimeAsync(HEATMAP_ATTEMPT_TIMEOUT_MS)

  await expect(result).resolves.toBe(answer)
  expect(mocked).toHaveBeenCalledTimes(2)
})

it('reports a request that stalls twice as an unreachable server, in words for the driver', async () => {
  vi.useFakeTimers()
  const stalls = (_grid: unknown, _load: unknown, signal?: AbortSignal) =>
    new Promise<HeatmapResponse>((_resolve, reject) => {
      signal?.addEventListener('abort', () => reject(aborted()))
    })
  mocked.mockImplementationOnce(stalls).mockImplementationOnce(stalls)

  const result = fetchHeatmapWithRetry(fixture, new AbortController().signal)
  const outcome = result.catch((error: unknown) => error)
  await vi.advanceTimersByTimeAsync(HEATMAP_ATTEMPT_TIMEOUT_MS * 2)

  // Not the browser's "The operation was aborted.": the driver did not abort anything.
  expect(await outcome).toMatchObject({ code: 'network_error', message: NETWORK_MESSAGE })
  expect(mocked).toHaveBeenCalledTimes(2)
})

it('does not retry once the caller has cancelled', async () => {
  const controller = new AbortController()
  mocked.mockImplementationOnce(
    (_grid, _load, signal) =>
      new Promise((_resolve, reject) => {
        signal?.addEventListener('abort', () => reject(aborted()))
      }),
  )

  const result = fetchHeatmapWithRetry(fixture, controller.signal)
  controller.abort()

  await expect(result).rejects.toMatchObject({ name: 'AbortError' })
  expect(mocked).toHaveBeenCalledTimes(1)
})
