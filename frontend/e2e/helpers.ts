import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, type Page } from '@playwright/test'
import type { HeatmapResponse, RoutesFound, TripPlan } from '../src/api/types'
import type { MapDebugState } from '../src/map/MapController'

function fixture<T>(name: string): T {
  const path = fileURLToPath(new URL(`./fixtures/${name}`, import.meta.url))
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

/** The routes, plan and heatmap that backend/scripts/dump_fixtures.py writes from the fakes. */
export const routesFixture = fixture<RoutesFound>('routes.json')
export const planFixture = fixture<TripPlan>('plan.json')
export const heatmapFixture = fixture<HeatmapResponse>('heatmap.json')

export const json = (body: unknown, status = 200) => ({
  status,
  contentType: 'application/json',
  body: JSON.stringify(body),
})

/** A plan as the server streams it: the routes on one line, then the plan (or an error). */
const planStream = (last: object = { event: 'plan', plan: planFixture }) => ({
  status: 200,
  contentType: 'application/x-ndjson',
  body: `${JSON.stringify({ event: 'routes', ...routesFixture })}\n${JSON.stringify(last)}\n`,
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

const places = [planFixture.trip.origin, planFixture.trip.destination]

/** Answer every API call from the fixtures. No test reaches a real provider. */
async function mockApi(page: Page): Promise<void> {
  await page.route('**/api/health', (route) =>
    route.fulfill(json({ status: 'ok', time: '2026-12-08T20:00:00Z' })),
  )
  await page.route('**/api/geocode/suggest**', (route) =>
    route.fulfill(json({ query: 'fix', source: 'photon', results: places })),
  )
  await page.route('**/api/plan', (route) => route.fulfill(planStream()))
  await page.route('**/api/plan/prepare', (route) => route.fulfill({ status: 204 }))
  await page.route('**/api/heatmap', (route) => route.fulfill(json(heatmapFixture)))
}

/**
 * Make the page's plan request arrive in its two lines at moments the test
 * chooses: `window.__sendRoutes()` and then `window.__sendPlan()`. A mocked
 * route can only answer all at once, so the request is answered in the page.
 * Call this before `openApp`.
 */
export async function holdPlanStream(page: Page, last?: object): Promise<void> {
  const lines = planStream(last).body.split('\n').filter(Boolean)
  await page.addInitScript((lines) => {
    const realFetch = window.fetch
    const encoder = new TextEncoder()
    window.fetch = (input, init) => {
      if (!String(input).endsWith('/api/plan')) return realFetch(input, init)
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          const hooks = window as unknown as Record<string, () => void>
          hooks.__sendRoutes = () => controller.enqueue(encoder.encode(`${lines[0]}\n`))
          hooks.__sendPlan = () => {
            controller.enqueue(encoder.encode(`${lines[1]}\n`))
            controller.close()
          }
        },
      })
      const headers = { 'Content-Type': 'application/x-ndjson' }
      return Promise.resolve(new Response(body, { status: 200, headers }))
    }
  }, lines)
}

/** Send one of the two lines held back by `holdPlanStream`. */
export const sendLine = (page: Page, which: 'Routes' | 'Plan') =>
  page.evaluate(
    (name) => (window as unknown as Record<string, () => void>)[name](),
    `__send${which}`,
  )

export const mapView = (page: Page) => page.locator('.map-view')
export const placeInput = (page: Page, label: string) => page.getByRole('combobox', { name: label })

/** Open the app and wait until the map has loaded its style and layers. */
export async function openApp(page: Page): Promise<void> {
  await mockApi(page)
  await page.goto('/')
  await expect(mapView(page)).toHaveAttribute('data-map-ready', 'true')
}

/** Type a place name as a driver would and pick the first suggestion. For the hosted site. */
export async function choosePlace(page: Page, label: string, text: string): Promise<void> {
  const input = placeInput(page, label)
  await input.pressSequentially(text, { delay: 40 })
  await page.getByRole('option').first().click()
  await expect(input).not.toHaveValue(text)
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

/** Fill the form, submit it, and wait for the plan, its heatmap and the routes drawn on the map. */
export async function planTrip(page: Page): Promise<void> {
  await fillPlaces(page)
  await page.getByRole('button', { name: 'Plan trip' }).click()
  // The plan's own rows: the rows shown while it loads are not buttons.
  await expect(page.locator('button.route-card')).toHaveCount(planFixture.routes.length)
  await expect(mapView(page)).toHaveAttribute(
    'data-heatmap-points',
    String(planFixture.heatmap.points.length),
  )
  // The map draws a frame or two after the data arrives. A test may click a
  // route at once. Software rendering on a busy machine can need seconds for it.
  await expect
    .poll(async () => (await debugState(page)).renderedSelectedFeatures, { timeout: 20_000 })
    .toBeGreaterThan(0)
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
