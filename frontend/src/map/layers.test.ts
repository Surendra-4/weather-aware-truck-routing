import { describe, expect, it } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import routes from '../../e2e/fixtures/routes.json'
import type { Checkpoint, RoutesFound, TripPlan } from '../api/types'
import {
  checkpointCollection,
  checkpointPopup,
  etaLabelFilter,
  placeCollection,
  setByText,
} from './checkpointLayers'
import { EARTH_SOURCE, EARTH_WATER, earthLayer, veiledFills } from './earthLayer'
import {
  badgeCheckpoint,
  badgeKeepouts,
  previewCollection,
  previewLayers,
  routeCollection,
  routeLayers,
  selectedFilter,
  unselectedFilter,
} from './routeLayers'

// Importing the fixture as a TripPlan also checks that it still matches the API types.
const fixture = plan as unknown as TripPlan
const routeB = fixture.routes.find((route) => route.id === 'B')!
const severe = routeB.checkpoints.find((checkpoint) => checkpoint.risk.level === 'severe')!

function checkpointWith(risk: Partial<Checkpoint['risk']>): Checkpoint {
  return { ...severe, risk: { ...severe.risk, ...risk } }
}

describe('the land under the map', () => {
  it("is the base map's own picture of the earth, drawn as an image", () => {
    expect(earthLayer).toMatchObject({ type: 'raster', source: EARTH_SOURCE })
    expect(EARTH_SOURCE).toBe('ne2_shaded')
  })

  it('shows strongly across a whole trip and fades as the map closes in on a town', () => {
    const opacity = earthLayer.paint![
      'raster-opacity' as keyof typeof earthLayer.paint
    ] as unknown[]
    // ['interpolate', ['linear'], ['zoom'], zoom, value, zoom, value]
    const [nearZoom, near, farZoom, far] = opacity.slice(3) as number[]

    expect(nearZoom).toBeLessThan(farZoom)
    expect(near).toBeGreaterThan(far)
    expect(near).toBeLessThanOrEqual(1)
    // Still there in a town, where the picture has no detail left: a wash, not a blank.
    expect(far).toBeGreaterThan(0.2)
  })

  it("lets the land through the base map's grey fills, and paints water blue", () => {
    expect(Object.keys(veiledFills)).toEqual(['park', 'landuse_residential', 'landcover_wood'])
    expect(Object.values(veiledFills).every((kept) => kept > 0 && kept < 0.5)).toBe(true)
    expect(EARTH_WATER).toMatch(/^#[0-9a-f]{6}$/)
  })
})

describe('routes found, before their weather is known', () => {
  const found = routes as unknown as RoutesFound

  it('makes one whole line per route, with no level to colour it by', () => {
    const collection = previewCollection(found.routes)

    expect(collection.features).toHaveLength(3)
    expect(collection.features[0].geometry.coordinates).toEqual(found.routes[0].coordinates)
    expect(collection.features.every((feature) => !('level' in feature.properties!))).toBe(true)
  })

  it('draws them as a route line with no colour in it yet: ink casing, paper inside', () => {
    const [casing, core] = previewLayers
    const drawn = routeLayers(null)
    const unselected = (id: string) => drawn.find((layer) => layer.id === id)!
    expect(casing.paint).toEqual(unselected('routes-unselected-casing').paint)
    expect(core.paint).toEqual({
      ...unselected('routes-unselected').paint,
      'line-color': '#ffffff',
    })
  })

  it('follows the roads the plan will colour', () => {
    const drawn = routeCollection(fixture.routes)
    for (const route of found.routes) {
      const segments = drawn.features.filter((feature) => feature.properties.route_id === route.id)
      expect(segments[0].geometry.coordinates[0]).toEqual(route.coordinates[0])
      expect(segments.at(-1)!.geometry.coordinates.at(-1)).toEqual(route.coordinates.at(-1))
    }
  })
})

describe('route features', () => {
  it('makes one line per segment, tagged with its route and level', () => {
    const collection = routeCollection(fixture.routes)
    const segments = fixture.routes.reduce((sum, route) => sum + route.segments.length, 0)
    expect(collection.features).toHaveLength(segments)
    const levels = collection.features
      .filter((feature) => feature.properties.route_id === 'B')
      .map((feature) => feature.properties.level)
    expect(levels).toEqual(['low', 'severe', 'low'])
  })

  it('builds filters that split the selected route from the others', () => {
    expect(selectedFilter('B')).toEqual(['==', ['get', 'route_id'], 'B'])
    expect(unselectedFilter('B')).toEqual(['!=', ['get', 'route_id'], 'B'])
    expect(selectedFilter(null)).toEqual(['==', ['get', 'route_id'], ''])
  })

  it('puts each badge at the checkpoint nearest its share of the route', () => {
    // Route B is 110 miles; its badge sits nearest the halfway point, mile 55.
    expect(badgeCheckpoint(routeB).mile).toBe(50)
  })

  it("holds each badge's place among the map labels, as wide as the badge is shown", () => {
    const at = badgeCheckpoint(routeB)
    const [wide] = badgeKeepouts([routeB], false).features
    expect(wide.geometry.coordinates).toEqual([at.lon, at.lat])
    expect(wide.properties.text).toContain('2 h 12 min · 110 mi')
    // Where the page shows only the letter, only the letter's width is held.
    expect(badgeKeepouts([routeB], true).features[0].properties.text).toBe('B')
  })
})

describe('checkpoint features', () => {
  it('makes one point per checkpoint with a time label', () => {
    const collection = checkpointCollection(fixture.routes)
    const checkpoints = fixture.routes.reduce((sum, route) => sum + route.checkpoints.length, 0)
    expect(collection.features).toHaveLength(checkpoints)
    const first = collection.features[0]
    expect(first.geometry.coordinates).toEqual([
      fixture.routes[0].checkpoints[0].lon,
      fixture.routes[0].checkpoints[0].lat,
    ])
    expect(first.properties.eta_label).toMatch(/\d{1,2}:\d{2}/)
  })

  it('marks the two ends of each route, which the place labels speak for', () => {
    const ends = checkpointCollection([routeB]).features.map((feature) => feature.properties.edge)
    expect(ends).toEqual([true, false, false, false, false, true])
    expect(etaLabelFilter('B', true)).toEqual([
      'all',
      ['==', ['get', 'route_id'], 'B'],
      ['!', ['get', 'edge']],
      ['==', ['get', 'upright'], true],
    ])
  })

  it('tells a stretch that runs north-south from one that runs east-west', () => {
    const along = (step: { lat: number; lon: number }) => ({
      ...routeB,
      checkpoints: routeB.checkpoints.map((checkpoint, index) => ({
        ...checkpoint,
        lat: 40 + step.lat * index,
        lon: -100 + step.lon * index,
      })),
    })
    const upright = (route: typeof routeB) =>
      checkpointCollection([route]).features.map((feature) => feature.properties.upright)

    expect(new Set(upright(along({ lat: 0.3, lon: 0.1 })))).toEqual(new Set([true]))
    expect(new Set(upright(along({ lat: 0.1, lon: 0.3 })))).toEqual(new Set([false]))
  })

  it("labels both ends of every route with the place and that route's time", () => {
    const places = placeCollection(fixture).features
    expect(places).toHaveLength(fixture.routes.length * 2)
    const [from, to] = places.filter((feature) => feature.properties.route_id === 'B')
    expect(from.properties.label).toMatch(
      new RegExp(`^${fixture.trip.origin.label.split(',')[0]}\\n\\d{1,2}:\\d{2}`),
    )
    expect(to.geometry.coordinates).toEqual([
      routeB.checkpoints.at(-1)!.lon,
      routeB.checkpoints.at(-1)!.lat,
    ])
    expect(placeCollection(null).features).toEqual([])
  })

  it('sets a place label below its pin when the route leaves the pin northwards', () => {
    // A route that runs due north: it leaves the origin northwards and reaches the
    // destination from the south.
    const north = {
      ...routeB,
      checkpoints: routeB.checkpoints.map((checkpoint, index) => ({
        ...checkpoint,
        lat: 40 + 0.3 * index,
        lon: -100,
      })),
    }
    const [from, to] = placeCollection({ ...fixture, routes: [north] }).features
    expect(from.properties.anchor).toBe('top')
    expect(to.properties.anchor).toBe('bottom')
  })
})

describe('setByText', () => {
  it('names the load rule when it raised the wind level', () => {
    expect(setByText(severe)).toBe('wind (load rule L3)')
  })

  it('lists every factor that reaches the checkpoint level', () => {
    const checkpoint = checkpointWith({
      level: 'high',
      wind_level: 'high',
      rain_level: 'high',
      snow_level: 'low',
      load_rule: null,
    })
    expect(setByText(checkpoint)).toBe('wind, rain')
  })

  it('leaves the load rule out when another factor set the level', () => {
    const checkpoint = checkpointWith({ level: 'no_travel', snow_level: 'no_travel' })
    expect(setByText(checkpoint)).toBe('snow')
  })
})

describe('checkpointPopup', () => {
  it('shows the raw values beside the level they produce', () => {
    const text = checkpointPopup('B', severe).textContent ?? ''
    expect(text).toContain('Route B · mile 50')
    expect(text).toContain('40.0 mph')
    expect(text).toContain('42.0 mph')
    expect(text).toContain('0.000 in/hr')
    expect(text).toContain('Severe')
    expect(text).toContain('Set by: wind (load rule L3)')
  })
})
