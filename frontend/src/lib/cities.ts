import type { Place } from '../api/types'

/**
 * The cities of 15,000 people or more in the United States, Canada and Mexico,
 * largest first, as `scripts/build_cities.py` writes them from GeoNames.
 */
interface CityData {
  /** "State, Country" for each state or province. */
  regions: string[]
  /** Its postal abbreviation where there is one, otherwise "". */
  codes: string[]
  /** [name, region index, latitude, longitude] */
  cities: [string, number, number, number][]
}

/** A city with the forms its name can be typed in. */
interface City {
  place: Place
  /** "chicago illinois united states", "chicago il": typed text matches from the start of one. */
  keys: string[]
  /** The same from each later word of the name, so "york" finds New York City. */
  tails: string[]
}

export interface CityIndex {
  /** The largest cities whose name begins with the text, then those with a later word that does. */
  search: (text: string, limit: number) => Place[]
}

/** How a word may be shortened, each way round. */
const ABBREVIATIONS: Record<string, string> = {
  st: 'saint',
  ste: 'sainte',
  ft: 'fort',
  mt: 'mount',
}

/**
 * Text as it is compared: lower case, no accents, no punctuation, single
 * spaces. "Montréal" is found by "montreal" and "St. Louis" by "st louis".
 */
export function fold(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[.'’]/g, '')
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
}

/** The same text with "st", "ft" and "mt" written out. */
function spelledOut(folded: string): string {
  return folded
    .split(' ')
    .map((word) => ABBREVIATIONS[word] ?? word)
    .join(' ')
}

/** A folded text and, if it differs, its spelled-out form. */
function forms(text: string): string[] {
  const folded = fold(text)
  return [...new Set([folded, spelledOut(folded)])]
}

export function buildCityIndex(data: CityData): CityIndex {
  const cities: City[] = data.cities.map(([name, region, lat, lon]) => {
    const state = fold(data.regions[region])
    const code = data.codes[region].toLowerCase()
    const keys: string[] = []
    const tails: string[] = []
    for (const typed of forms(name)) {
      const words = typed.split(' ')
      for (const ending of code ? [state, code] : [state]) {
        keys.push(`${typed} ${ending}`)
        for (let from = 1; from < words.length; from += 1) {
          tails.push(`${words.slice(from).join(' ')} ${ending}`)
        }
      }
    }
    return { place: { label: `${name}, ${data.regions[region]}`, lat, lon }, keys, tails }
  })

  return {
    search(text, limit) {
      const typed = forms(text).filter(Boolean)
      if (typed.length === 0) return []
      const begins = (candidates: string[]) =>
        candidates.some((candidate) => typed.some((form) => candidate.startsWith(form)))
      const byName: Place[] = []
      const byLaterWord: Place[] = []
      // The list is largest first, so the first matches are the best ones.
      for (const city of cities) {
        if (begins(city.keys)) byName.push(city.place)
        else if (byLaterWord.length < limit && begins(city.tails)) byLaterWord.push(city.place)
        if (byName.length === limit) break
      }
      return [...byName, ...byLaterWord].slice(0, limit)
    },
  }
}

let loading: Promise<CityIndex> | null = null

/**
 * The city index. The list is its own file, fetched once, the first time this
 * is called, so it does not hold up the page.
 */
export function loadCities(): Promise<CityIndex> {
  loading ??= import('../data/cities.json')
    .then((module) => buildCityIndex(module.default as unknown as CityData))
    .catch((error: unknown) => {
      // Not kept: the next call asks for the file again.
      loading = null
      throw error
    })
  return loading
}
