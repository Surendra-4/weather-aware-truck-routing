import { useEffect, useState } from 'react'
import { fetchSuggestions, isAbortError } from '../api/client'
import type { Place } from '../api/types'
import { useDebouncedValue } from './useDebouncedValue'

export const SUGGEST_MIN_CHARS = 3

interface Answer {
  query: string
  results: Place[]
}

/**
 * Place suggestions for what the driver has typed.
 *
 * A request goes out once typing has paused for 250 ms and there are at least
 * three characters. `results` always belong to the text as it is now: while a
 * newer request is on its way they are empty and `loading` is true, so an
 * answer for earlier text can never be picked by mistake.
 */
export function useLocationSuggest(text: string): { results: Place[]; loading: boolean } {
  const query = useDebouncedValue(text.trim())
  const [answer, setAnswer] = useState<Answer | null>(null)
  const searchable = query.length >= SUGGEST_MIN_CHARS

  useEffect(() => {
    if (!searchable) return
    const controller = new AbortController()
    fetchSuggestions(query, controller.signal)
      .then((response) => setAnswer({ query, results: response.results }))
      .catch((error: unknown) => {
        // A cancelled request says nothing about this query; a failed one means no suggestions.
        if (!isAbortError(error)) setAnswer({ query, results: [] })
      })
    return () => controller.abort()
  }, [query, searchable])

  const typed = text.trim()
  if (typed.length < SUGGEST_MIN_CHARS) return { results: [], loading: false }
  const current = answer !== null && answer.query === typed
  return { results: current ? answer.results : [], loading: !current }
}
