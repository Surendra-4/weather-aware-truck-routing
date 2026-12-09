import { describe, expect, it } from 'vitest'
import { interpolateFrame } from './heatmapFrames'
import { heatRadiusBase, heatmapCollection, heatmapLayer } from './heatmapLayer'

// Two cells, three hours each.
const severity = [
  [0, 0.4, 1],
  [0.2, 0.2, 0.6],
]

describe('interpolateFrame', () => {
  it('returns a whole hour as it is', () => {
    expect(interpolateFrame(severity, 1)).toEqual([0.4, 0.2])
  })

  it('blends the two neighbouring hours for a fractional hour', () => {
    const frame = interpolateFrame(severity, 1.5)
    expect(frame[0]).toBeCloseTo(0.7)
    expect(frame[1]).toBeCloseTo(0.4)
  })

  it('clamps hours outside the data to its ends', () => {
    expect(interpolateFrame(severity, -3)).toEqual([0, 0.2])
    expect(interpolateFrame(severity, 99)).toEqual([1, 0.6])
  })

  it('reuses the array it is given', () => {
    const out = [9, 9, 9]
    expect(interpolateFrame(severity, 0, out)).toBe(out)
    expect(out).toEqual([0, 0.2])
  })

  it('returns nothing when there are no cells', () => {
    expect(interpolateFrame([], 12)).toEqual([])
  })
})

describe('heatmap layer', () => {
  it('uses a zoom-0 radius of two cell widths', () => {
    // 24 km cells on a 512 px world: 2 * 24000 / 40075016.686 * 512.
    expect(heatRadiusBase(24_000)).toBeCloseTo(0.613, 3)
  })

  it('doubles the radius with every zoom level', () => {
    const radius = heatmapLayer(24_000).paint?.['heatmap-radius'] as unknown[]
    expect(radius.slice(0, 3)).toEqual(['interpolate', ['exponential', 2], ['zoom']])
    expect(radius[6]).toBeCloseTo(heatRadiusBase(24_000) * 2 ** 22)
  })

  it('turns [lat, lon] cells into [lon, lat] points with a weight', () => {
    const collection = heatmapCollection([[41.875, -87.624]])
    expect(collection.features).toHaveLength(1)
    expect(collection.features[0].geometry.coordinates).toEqual([-87.624, 41.875])
    expect(collection.features[0].properties).toEqual({ w: 0 })
  })
})
