import { describe, expect, it } from 'vitest'
import data from '../data/cities.json'
import { buildCityIndex, fold, loadCities } from './cities'

// The real list, as the page loads it.
const index = buildCityIndex(data as unknown as Parameters<typeof buildCityIndex>[0])
const names = (text: string, limit = 6) => index.search(text, limit).map((place) => place.label)

describe('the city list', () => {
  it('holds a few thousand cities of the United States, Canada and Mexico', () => {
    expect(data.cities.length).toBeGreaterThan(4_000)
    const countries = new Set(data.regions.map((region) => region.split(', ').at(-1)))
    expect([...countries].sort()).toEqual(['Canada', 'Mexico', 'United States'])
  })

  it('gives every city a place in North America', () => {
    for (const [name, region, lat, lon] of data.cities as [string, number, number, number][]) {
      expect(name).not.toBe('')
      expect(data.regions[region]).toBeDefined()
      expect(lat).toBeGreaterThan(14)
      expect(lat).toBeLessThan(72)
      expect(lon).toBeGreaterThan(-168)
      expect(lon).toBeLessThan(-52)
    }
  })

  it('loads once, however often it is asked for', async () => {
    expect(loadCities()).toBe(loadCities())
    expect((await loadCities()).search('chicago', 1)[0].label).toBe(
      'Chicago, Illinois, United States',
    )
  })
})

describe('searching the city list', () => {
  it.each([
    ['chi', 'Chicago, Illinois, United States'],
    ['chic', 'Chicago, Illinois, United States'],
    ['new y', 'New York City, New York, United States'],
    ['los an', 'Los Angeles, California, United States'],
    ['san f', 'San Francisco, California, United States'],
    ['dal', 'Dallas, Texas, United States'],
    ['hou', 'Houston, Texas, United States'],
    ['den', 'Denver, Colorado, United States'],
    ['tor', 'Toronto, Ontario, Canada'],
    ['mexico', 'Mexico City, CDMX, Mexico'],
    ['wash', 'Washington, District of Columbia, United States'],
  ])('puts the largest city that begins with "%s" first', (typed, first) => {
    expect(names(typed)[0]).toBe(first)
  })

  it('lists the cities that begin with the text largest first', () => {
    const found = names('san')
    // The list itself is largest first, so its order is the order of size.
    const rank = (label: string) =>
      data.cities.findIndex(
        ([name, region]) => `${name}, ${data.regions[region as number]}` === label,
      )

    expect(found).toHaveLength(6)
    expect(found.every((label) => fold(label).startsWith('san'))).toBe(true)
    expect(found.map(rank)).toEqual(found.map(rank).sort((a, b) => a - b))
    expect(found.slice(1, 4)).toEqual([
      'San Antonio, Texas, United States',
      'San Diego, California, United States',
      'San Jose, California, United States',
    ])
  })

  it('gives a place its name, state and country, and where it is', () => {
    const [chicago] = index.search('chicago', 1)

    expect(chicago.label).toBe('Chicago, Illinois, United States')
    expect(chicago.lat).toBeCloseTo(41.85, 1)
    expect(chicago.lon).toBeCloseTo(-87.65, 1)
  })

  it.each([
    ['montreal', 'Montréal, Quebec, Canada'],
    ['MONTRÉAL', 'Montréal, Quebec, Canada'],
    ['ciudad jua', 'Ciudad Juárez, Chihuahua, Mexico'],
    ['winston salem', 'Winston-Salem, North Carolina, United States'],
    ['coeur d', "Coeur d'Alene, Idaho, United States"],
  ])('finds "%s" whatever its accents, case and punctuation', (typed, found) => {
    expect(names(typed)).toContain(found)
  })

  it.each([
    ['st louis', 'St. Louis, Missouri, United States'],
    ['st. lou', 'St. Louis, Missouri, United States'],
    ['saint louis', 'St. Louis, Missouri, United States'],
    ['st paul', 'Saint Paul, Minnesota, United States'],
    ['saint pa', 'Saint Paul, Minnesota, United States'],
    ['ft worth', 'Fort Worth, Texas, United States'],
    ['fort wo', 'Fort Worth, Texas, United States'],
  ])('reads "%s" with the word written short or in full', (typed, found) => {
    expect(names(typed)[0]).toBe(found)
  })

  it('does not take a half-typed "st" for "saint" only', () => {
    const found = names('st')

    expect(found).toContain('Stockton, California, United States')
    expect(found).toContain('St. Louis, Missouri, United States')
    expect(found).toContain('Saint Paul, Minnesota, United States')
  })

  it.each([
    ['springfield mo', 'Springfield, Missouri, United States'],
    ['springfield, mo', 'Springfield, Missouri, United States'],
    ['springfield, ill', 'Springfield, Illinois, United States'],
    ['springfield massachusetts', 'Springfield, Massachusetts, United States'],
    ['portland or', 'Portland, Oregon, United States'],
    ['portland me', 'Portland, Maine, United States'],
    ['vancouver bc', 'Vancouver, British Columbia, Canada'],
    ['vancouver wa', 'Vancouver, Washington, United States'],
    ['london on', 'London, Ontario, Canada'],
  ])('tells cities of one name apart by the state typed after it: "%s"', (typed, first) => {
    expect(names(typed)[0]).toBe(first)
  })

  it('finds a city by a later word of its name, after the cities that begin with the text', () => {
    expect(names('angeles')[0]).toBe('Los Angeles, California, United States')
    expect(names('worth')[0]).toBe('Fort Worth, Texas, United States')
    // York, Pennsylvania begins with the text, so it comes before New York City, which holds it.
    const york = names('york')
    expect(york[0]).toBe('York, Pennsylvania, United States')
    expect(york).toContain('New York City, New York, United States')
  })

  it('never returns more than it was asked for, nor a city twice', () => {
    const found = names('s', 6)

    expect(found).toHaveLength(6)
    expect(new Set(found).size).toBe(6)
    expect(names('new', 2)).toHaveLength(2)
  })

  it.each(['', '   ', '.,', 'zzzzqq', '1600 pennsylvania'])('finds nothing for "%s"', (typed) => {
    expect(names(typed)).toEqual([])
  })

  it('answers in well under a frame', () => {
    const started = performance.now()
    for (const typed of ['s', 'sa', 'san', 'san f', 'zzzz', 'chicago', 'york', 'springfield mo']) {
      for (let round = 0; round < 25; round += 1) index.search(typed, 6)
    }
    // 200 searches, including the ones that read the whole list.
    expect((performance.now() - started) / 200).toBeLessThan(4)
  })
})

describe('fold', () => {
  it.each([
    ['Montréal', 'montreal'],
    ["St. John's", 'st johns'],
    ['  Winston-Salem,  NC ', 'winston salem nc'],
    ['Ciudad Juárez', 'ciudad juarez'],
  ])('writes "%s" as it is compared', (text, folded) => {
    expect(fold(text)).toBe(folded)
  })
})
