import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, type Page } from '@playwright/test'
import type { HeatmapResponse, TripPlan } from '../src/api/types'
import type { MapController, MapDebugState } from '../src/map/MapController'

function fixture<T>(name: string): T {
  const path = fileURLToPath(new URL(`./fixtures/${name}`, import.meta.url))
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

/** The plan and heatmap that backend/scripts/dump_fixtures.py writes from the fakes. */
export const planFixture = fixture<TripPlan>('plan.json')
export const heatmapFixture = fixture<HeatmapResponse>('heatmap.json')

declare global {
  interface Window {
    __truckMap?: MapController
  }
}

export const json = (body: unknown, status = 200) => ({
  status,
  contentType: 'application/json',
  body: JSON.stringify(body),
})

/** An error answer in the API's envelope. */
export const apiError = (
  status: number,
  code: string,
  message: string,
  extra: { details?: Record<string, string>; retry_after_s?: number | null } = {},
) =>
  json(
    {
      error: {
        code,
        message,
        details: extra.details ?? {},
        retry_after_s: extra.retry_after_s ?? null,
      },
    },
    status,
  )

const places = [planFixture.trip.origin, planFixture.trip.destination].map((place) => ({
  label: place.label,
  lat: place.lat,
  lon: place.lon,
}))

/** Answer every API call from the fixtures. No test reaches a real provider. */
export async function mockApi(page: Page): Promise<void> {
  await page.route('**/api/health', (route) =>
    route.fulfill(json({ status: 'ok', time: '2026-12-08T20:00:00Z' })),
  )
  await page.route('**/api/geocode/suggest**', (route) =>
    route.fulfill(json({ query: 'fix', source: 'photon', results: places })),
  )
  await page.route('**/api/plan', (route) => route.fulfill(json(planFixture)))
  await page.route('**/api/heatmap', (route) => route.fulfill(json(heatmapFixture)))
}

export const mapView = (page: Page) => page.locator('.map-view')
export const placeInput = (page: Page, label: 'Origin' | 'Destination') =>
  page.getByRole('combobox', { name: label })

/** Open the app and wait until the map has loaded its style and layers. */
export async function openApp(page: Page): Promise<void> {
  await mockApi(page)
  await page.goto('/')
  await expect(mapView(page)).toHaveAttribute('data-map-ready', 'true')
}

/** Type in both place fields and pick a suggestion for each, as a driver would. */
export async function fillPlaces(page: Page): Promise<void> {
  for (const [label, option] of [
    ['Origin', 0],
    ['Destination', 1],
  ] as const) {
    await placeInput(page, label).pressSequentially('fix')
    await page.getByRole('option').nth(option).click()
  }
}

/** Fill the form, submit it, and wait for the plan and its heatmap. */
export async function planTrip(page: Page): Promise<void> {
  await fillPlaces(page)
  await page.getByRole('button', { name: 'Plan trip' }).click()
  await expect(page.locator('.route-card')).toHaveCount(planFixture.routes.length)
  await expect(mapView(page)).toHaveAttribute(
    'data-heatmap-points',
    String(planFixture.heatmap.points.length),
  )
}

/** What the map itself reports: its layers, features, selection and heatmap weights. */
export function debugState(page: Page): Promise<MapDebugState> {
  return page.evaluate(() => window.__truckMap!.debugState())
}

/** Wait for the frame in which the map applies a pending heatmap hour. */
export function nextFrame(page: Page): Promise<void> {
  return page.evaluate(
    () =>
      new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      ),
  )
}

/** Click the map at a coordinate, as a real pointer would. */
export async function clickMapAt(page: Page, lon: number, lat: number): Promise<void> {
  const [x, y] = await page.evaluate(
    ([lng, latitude]) => window.__truckMap!.debugProject(lng, latitude),
    [lon, lat],
  )
  const box = await mapView(page).boundingBox()
  if (!box) throw new Error('The map is not on screen')
  await page.mouse.click(box.x + x, box.y + y)
}

export const route = (id: string) => {
  const found = planFixture.routes.find((item) => item.id === id)
  if (!found) throw new Error(`No route ${id} in the fixture`)
  return found
}
