import { describe, expect, it } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import type { Checkpoint, TripPlan } from '../api/types'
import { checkpointCollection, checkpointPopup, setByText } from './checkpointLayers'
import { badgeCheckpoint, routeCollection, selectedFilter, unselectedFilter } from './routeLayers'

// Importing the fixture as a TripPlan also checks that it still matches the API types.
const fixture = plan as unknown as TripPlan
const routeB = fixture.routes.find((route) => route.id === 'B')!
const severe = routeB.checkpoints.find((checkpoint) => checkpoint.risk.level === 'severe')!

function checkpointWith(risk: Partial<Checkpoint['risk']>): Checkpoint {
  return { ...severe, risk: { ...severe.risk, ...risk } }
}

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
