import { useEffect, useState } from 'react'
import { NETWORK_MESSAGE, fetchSuggestions, isAbortError } from '../api/client'
import { ApiError, type Place } from '../api/types'
import { fold, loadCities, type CityIndex } from '../lib/cities'
import { useDebouncedValue } from './useDebouncedValue'

/** The fewest characters the city list is searched for. */
export const CITY_MIN_CHARS = 2
/** The fewest characters the server searches for. */
export const SUGGEST_MIN_CHARS = 3
/** How many places a field offers. */
const SUGGEST_LIMIT = 6
/** How long typing must pause before the server is asked, when no city fits the text. */
const SEARCH_PAUSE_MS = 250
/**
 * The same when cities are already on offer. A driver who is typing a city
 * picks it and the server is never asked; one who stops and looks further is
 * after something the list does not hold.
 */
const SEARCH_PAUSE_WITH_CITIES_MS = 700

/** What the server answered for a text, kept for as long as the page is open. */
const answers = new Map<string, Place[]>()

/** The text as the server is asked for it, so "Chicago " and "chicago" share one answer. */
const asked = (text: string) => text.trim().replace(/\s+/g, ' ').toLowerCase()

/** Ask the server for places, once per text. */
async function serverPlaces(text: string, signal?: AbortSignal): Promise<Place[]> {
  const query = asked(text)
  const known = answers.get(query)
  if (known) return known
  const { results } = await fetchSuggestions(query, signal)
  answers.set(query, results)
  return results
}

/** True if two places are the same town under two spellings of its label. */
function samePlace(a: Place, b: Place): boolean {
  const name = (place: Place) => fold(place.label.split(',')[0])
  return name(a) === name(b) && Math.abs(a.lat - b.lat) < 0.25 && Math.abs(a.lon - b.lon) < 0.25
}

/** Cities first, then what the server found that is not among them. */
function merged(cities: Place[], others: Place[]): Place[] {
  const extra = others.filter((other) => !cities.some((city) => samePlace(city, other)))
  return [...cities, ...extra].slice(0, SUGGEST_LIMIT)
}

/** True if the city list alone does not fill the list, so the server is worth asking. */
const needsServer = (text: string, cities: Place[]) =>
  text.trim().length >= SUGGEST_MIN_CHARS && cities.length < SUGGEST_LIMIT

/**
 * The first place for typed text, or null: what "Plan trip" plans with when
 * text was typed and nothing was picked from the list.
 */
export async function firstPlace(text: string): Promise<Place | null> {
  const typed = text.trim()
  const index = await loadCities().catch(() => null)
  const [city] = typed.length >= CITY_MIN_CHARS && index ? index.search(typed, 1) : []
  if (city || typed.length < SUGGEST_MIN_CHARS) return city ?? null
  // A search that fails finds no place, and the form asks the driver to choose one.
  return (await serverPlaces(typed).catch(() => []))[0] ?? null
}

/** Clear what the server is remembered to have answered. For tests. */
export const forgetAnswers = () => answers.clear()

interface Answer {
  query: string
  results: Place[]
  /** Why the search failed, in words for the driver, or null. */
  error: string | null
}

interface Suggestions {
  results: Place[]
  loading: boolean
  error: string | null
}

/**
 * Place suggestions for what the driver has typed.
 *
 * Cities come from a list the page holds, so they appear with each keystroke,
 * largest first. The server is asked for addresses and small towns only when
 * the cities do not fill the list, once there are at least three characters
 * and typing has paused: briefly when no city fits, for longer when some do.
 * Every answer is kept, so a text is asked for once.
 *
 * While an answer is on its way, places from the last answer stay in the list
 * as long as they still contain the text. Nothing is ever offered that does
 * not match the text as it is now. `error` is the server's message when the
 * search for the text as it is now failed.
 */
export function useLocationSuggest(text: string): Suggestions {
  const typed = text.trim()
  const [index, setIndex] = useState<CityIndex | null>(null)
  // What the server last answered, and for which text.
  const [answer, setAnswer] = useState<Answer | null>(null)

  useEffect(() => {
    let wanted = true
    void loadCities().then(
      (loaded) => wanted && setIndex(loaded),
      // Without the list every place is searched on the server, which is slower and still works.
      () => console.warn('The city list could not be loaded. Places are searched on the server.'),
    )
    return () => {
      wanted = false
    }
  }, [])

  const cities = index && typed.length >= CITY_MIN_CHARS ? index.search(typed, SUGGEST_LIMIT) : []
  const query = useDebouncedValue(
    needsServer(typed, cities) ? asked(typed) : '',
    cities.length ? SEARCH_PAUSE_WITH_CITIES_MS : SEARCH_PAUSE_MS,
  )

  useEffect(() => {
    if (!query) return
    const controller = new AbortController()
    serverPlaces(query, controller.signal)
      .then((results) => setAnswer({ query, results, error: null }))
      .catch((error: unknown) => {
        // A cancelled request says nothing about this text.
        if (isAbortError(error)) return
        const message = error instanceof ApiError ? error.message : NETWORK_MESSAGE
        setAnswer({ query, results: [], error: message })
      })
    return () => controller.abort()
  }, [query])

  if (!needsServer(typed, cities)) return { results: cities, loading: false, error: null }
  const current = answer?.query === asked(typed) ? answer : null
  const known = answers.get(asked(typed)) ?? current?.results
  if (known)
    return { results: merged(cities, known), loading: false, error: current?.error ?? null }
  // Still waiting: what the last answer held is shown if it still fits the text.
  const fits = (place: Place) => fold(place.label).includes(fold(typed))
  const held = answer?.results.filter(fits) ?? []
  return { results: merged(cities, held), loading: true, error: null }
}
