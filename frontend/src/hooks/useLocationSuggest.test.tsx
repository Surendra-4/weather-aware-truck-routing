import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchSuggestions } from '../api/client'
import { ApiError, type Place } from '../api/types'
import { fold, loadCities } from '../lib/cities'
import { firstPlace, forgetAnswers, useLocationSuggest } from './useLocationSuggest'

vi.mock('../api/client', async (original) => ({
  ...(await original<typeof import('../api/client')>()),
  fetchSuggestions: vi.fn(),
}))
vi.mock('../lib/cities', async (original) => ({
  ...(await original<typeof import('../lib/cities')>()),
  loadCities: vi.fn(),
}))

const place = (label: string, lat = 40, lon = -90): Place => ({ label, lat, lon })
const chicago = place('Chicago, Illinois, United States', 41.85, -87.65)
// Seven cities that begin with "spring": one more than a field offers.
const springs = [1, 2, 3, 4, 5, 6, 7].map((n) => place(`Springfield ${n}, State, United States`, n))
const cities = [chicago, place('Chico, California, United States', 39.7, -121.8), ...springs]
const server = vi.mocked(fetchSuggestions)

/** A small city list that matches from the start of a label, in the order given. */
const index = {
  search: (text: string, limit: number) =>
    cities.filter((city) => fold(city.label).startsWith(fold(text))).slice(0, limit),
}

const answer = (results: Place[]) => ({ query: '', source: 'photon', results })
/**
 * Type a text into a field that was empty when the page opened, by which time
 * the city list has long arrived.
 */
async function typing(text: string) {
  const hook = renderHook((typed) => useLocationSuggest(typed), { initialProps: '' })
  await act(() => vi.advanceTimersByTimeAsync(0))
  hook.rerender(text)
  return hook
}
/** Long enough for the server to be asked, whether or not cities are on offer. */
const pause = () => act(() => vi.advanceTimersByTimeAsync(700))

beforeEach(() => {
  vi.useFakeTimers()
  forgetAnswers()
  server.mockReset()
  server.mockResolvedValue(answer([]))
  vi.mocked(loadCities).mockResolvedValue(index)
})
afterEach(() => vi.useRealTimers())

describe('cities', () => {
  it('are offered at once, with no request and nothing to wait for', async () => {
    const { result } = await typing('chi')

    expect(result.current.results.map((found) => found.label)).toEqual([
      'Chicago, Illinois, United States',
      'Chico, California, United States',
    ])
    expect(server).not.toHaveBeenCalled()
  })

  it('are offered from the second letter', async () => {
    const { result, rerender } = await typing('c')
    expect(result.current).toEqual({ results: [], loading: false, error: null })

    rerender('ch')

    expect(result.current.results).toHaveLength(2)
    expect(result.current.loading).toBe(false)
  })

  it('follow every keystroke without a pause', async () => {
    const { result, rerender } = await typing('chi')

    rerender('chic')
    expect(result.current.results).toHaveLength(2)
    rerender('chica')

    expect(result.current.results).toEqual([chicago])
  })

  it('fill the list by themselves when there are enough, and the server is left alone', async () => {
    const { result } = await typing('spring')
    await pause()

    expect(result.current.results).toEqual(springs.slice(0, 6))
    expect(result.current.loading).toBe(false)
    expect(server).not.toHaveBeenCalled()
  })
})

describe('the server', () => {
  it('is asked for what the cities do not fill, once typing has paused', async () => {
    const wacker = place('233 South Wacker Drive, Chicago, Illinois, United States')
    server.mockResolvedValue(answer([wacker]))
    const { result } = await typing('chicago')
    expect(result.current).toEqual({ results: [chicago], loading: true, error: null })

    // A city is on offer, so the server is left alone for a longer pause.
    await act(() => vi.advanceTimersByTimeAsync(699))
    expect(server).not.toHaveBeenCalled()
    await act(() => vi.advanceTimersByTimeAsync(1))

    expect(server).toHaveBeenCalledTimes(1)
    expect(server.mock.calls[0][0]).toBe('chicago')
    // The city stays first; what the server found follows it.
    expect(result.current).toEqual({ results: [chicago, wacker], loading: false, error: null })
  })

  it('is asked after a short pause when no city fits the text', async () => {
    await typing('1600 penn')

    await act(() => vi.advanceTimersByTimeAsync(249))
    expect(server).not.toHaveBeenCalled()
    await act(() => vi.advanceTimersByTimeAsync(1))

    expect(server).toHaveBeenCalledTimes(1)
  })

  it('is not asked for fewer than three characters', async () => {
    const { result } = await typing('zz')
    await pause()

    expect(server).not.toHaveBeenCalled()
    expect(result.current).toEqual({ results: [], loading: false, error: null })
  })

  it('is asked in lower case with single spaces, so one text has one answer', async () => {
    await typing('  1600  Pennsylvania ')
    await pause()

    expect(server.mock.calls[0][0]).toBe('1600 pennsylvania')
  })

  it('does not repeat a city the list already gave', async () => {
    // The same town as the provider writes it, a few miles from the list's point.
    const again = place('Chicago, Illinois, United States', 41.8756, -87.6244)
    const heights = place('Chicago Heights, Illinois, United States', 41.5, -87.6)
    server.mockResolvedValue(answer([again, heights]))
    const { result } = await typing('chicago')
    await pause()

    expect(result.current.results).toEqual([chicago, heights])
  })

  it('keeps a town of the same name that is somewhere else', async () => {
    const elsewhere = place('Chicago, Ontario, Canada', 48.4, -89.3)
    server.mockResolvedValue(answer([elsewhere]))
    const { result } = await typing('chicago')
    await pause()

    expect(result.current.results).toEqual([chicago, elsewhere])
  })

  it('is asked for a text once, however often it is typed again', async () => {
    const wacker = place('233 South Wacker Drive, Chicago, Illinois, United States')
    server.mockResolvedValue(answer([wacker]))
    const { result, rerender } = await typing('233 south')
    await pause()
    expect(result.current.results).toEqual([wacker])

    rerender('233 sout')
    await pause()
    rerender('233 south')

    // Known already: on screen at once, without waiting for the pause.
    expect(result.current).toEqual({ results: [wacker], loading: false, error: null })
    await pause()
    expect(server.mock.calls.map(([query]) => query)).toEqual(['233 south', '233 sout'])
  })

  it('leaves the last answer on screen while the next is on its way, where it still fits', async () => {
    const wacker = place('233 South Wacker Drive, Chicago, Illinois, United States')
    const state = place('233 South State Street, Chicago, Illinois, United States')
    server.mockResolvedValueOnce(answer([wacker, state]))
    const { result, rerender } = await typing('233 south')
    await pause()
    expect(result.current.results).toEqual([wacker, state])

    server.mockReturnValueOnce(new Promise(() => undefined))
    rerender('233 south w')

    // Wacker Drive still holds the text. State Street does not, and is never offered for it.
    expect(result.current).toEqual({ results: [wacker], loading: true, error: null })
  })

  it("failing leaves the cities, stops the waiting and gives the server's own words", async () => {
    server.mockRejectedValue(
      new ApiError('geocoding_unavailable', 'Place search is unavailable right now.'),
    )
    const { result } = await typing('chicago')
    await pause()

    expect(result.current).toEqual({
      results: [chicago],
      loading: false,
      error: 'Place search is unavailable right now.',
    })
  })

  it('drops the failure as soon as the text changes', async () => {
    server.mockRejectedValueOnce(new ApiError('geocoding_unavailable', 'Unavailable.'))
    const { result, rerender } = await typing('1600 penn')
    await pause()
    expect(result.current.error).toBe('Unavailable.')

    rerender('1600 penns')

    expect(result.current).toEqual({ results: [], loading: true, error: null })
  })

  it('still answers when the city list could not be loaded', async () => {
    vi.mocked(loadCities).mockRejectedValue(new Error('offline'))
    server.mockResolvedValue(answer([chicago]))
    const { result } = await typing('chicago')
    await pause()

    expect(result.current).toEqual({ results: [chicago], loading: false, error: null })
  })
})

describe('firstPlace, for text that was typed and not picked', () => {
  beforeEach(() => vi.useRealTimers())

  it('is the largest city that fits, without a request', async () => {
    await expect(firstPlace(' chic ')).resolves.toEqual(chicago)
    expect(server).not.toHaveBeenCalled()
  })

  it("is the server's first place when no city fits", async () => {
    const wacker = place('233 South Wacker Drive, Chicago, Illinois, United States')
    server.mockResolvedValue(answer([wacker]))

    await expect(firstPlace('233 south wacker')).resolves.toEqual(wacker)
  })

  it.each(['', 'z', 'zz'])('is nothing for "%s", and the server is not asked', async (text) => {
    await expect(firstPlace(text)).resolves.toBeNull()
    expect(server).not.toHaveBeenCalled()
  })

  it('is nothing when the server fails or finds nothing', async () => {
    server.mockRejectedValueOnce(new ApiError('geocoding_unavailable', 'Unavailable.'))
    await expect(firstPlace('nowhere at all')).resolves.toBeNull()

    server.mockResolvedValueOnce(answer([]))
    await expect(firstPlace('nowhere else')).resolves.toBeNull()
  })

  it('uses what the field already asked the server', async () => {
    const wacker = place('233 South Wacker Drive, Chicago, Illinois, United States')
    server.mockResolvedValue(answer([wacker]))
    await firstPlace('233 south wacker')

    await expect(firstPlace('233 South Wacker ')).resolves.toEqual(wacker)

    await waitFor(() => expect(server).toHaveBeenCalledTimes(1))
  })
})
