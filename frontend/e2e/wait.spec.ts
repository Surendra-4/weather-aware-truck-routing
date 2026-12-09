import { expect, test } from '@playwright/test'
import {
  debugState,
  fillPlaces,
  holdPlanStream,
  mapView,
  openApp,
  placeInput,
  planFixture,
  routesFixture,
  sendLine,
} from './helpers'

const { origin, destination } = planFixture.trip

test('each place is pinned on the map as it is picked, and the map goes to it', async ({
  page,
}) => {
  await openApp(page)
  const before = await debugState(page)
  expect(before.placePins).toEqual([])

  await placeInput(page, 'Origin').pressSequentially('fix')
  await page.getByRole('option').nth(0).click()
  await expect(page.locator('.place-pin-origin')).toBeVisible()
  await expect(page.locator('.place-pin-destination')).toHaveCount(0)
  const one = await debugState(page)
  expect(one.placePins).toEqual(['origin'])
  expect(one.center[0]).toBeCloseTo(origin.lon, 3)
  expect(one.center[1]).toBeCloseTo(origin.lat, 3)

  await placeInput(page, 'Destination').pressSequentially('fix')
  await page.getByRole('option').nth(1).click()
  await expect(page.locator('.place-pin-destination')).toBeVisible()
  const both = await debugState(page)
  expect(both.placePins).toEqual(['origin', 'destination'])
  // Both places are in view: the camera sits between them.
  expect(both.center[0]).toBeCloseTo((origin.lon + destination.lon) / 2, 1)
  expect(both.zoom).toBeGreaterThan(before.zoom)

  // A place that is typed over loses its pin.
  await placeInput(page, 'Origin').fill('fixt')
  await expect(page.locator('.place-pin-origin')).toHaveCount(0)
})

test('the routes are asked for once, as soon as both places are chosen', async ({ page }) => {
  await openApp(page)
  const prepared: unknown[] = []
  page.on('request', (request) => {
    if (request.url().endsWith('/api/plan/prepare')) prepared.push(request.postDataJSON())
  })

  await fillPlaces(page)
  await expect.poll(() => prepared.length).toBe(1)
  expect(prepared[0]).toMatchObject({
    origin: { label: origin.label },
    destination: { label: destination.label },
    load_lb: 30000,
  })

  // Another sampling interval reads the weather at other points of the same routes.
  await page.getByText('50 miles').click()
  await page.waitForTimeout(1200)
  expect(prepared).toHaveLength(1)

  // Another load can mean other roads.
  await page.getByLabel('Load weight (lb)').fill('42000')
  await expect.poll(() => prepared.length).toBe(2)
})

test('the plan is asked for as a stream', async ({ page }) => {
  await openApp(page)
  const asked = page.waitForRequest('**/api/plan')

  await fillPlaces(page)
  await page.getByRole('button', { name: 'Plan trip' }).click()

  expect((await asked).headers().accept).toContain('application/x-ndjson')
  await expect(page.locator('button.route-card')).toHaveCount(3)
})

test('the wait shows its two steps: routes in ink as soon as they are found, then the plan', async ({
  page,
}) => {
  await holdPlanStream(page)
  await openApp(page)
  await fillPlaces(page)
  await page.getByRole('button', { name: 'Plan trip' }).click()

  // Step 1: nothing is known yet but the two places.
  await expect(page.locator('.plan-status')).toHaveText('Finding truck routes')
  await expect(page.getByRole('status')).toContainText('Step 1 of 2')
  await expect(page.locator('.plan-steps .active')).toHaveCount(1)
  await expect(page.locator('.plan-elapsed')).toHaveText(/^\d+ s$/)
  expect((await debugState(page)).previewFeatures).toBe(0)
  await expect(page.getByLabel('Forecast hour')).toHaveCount(0)

  // Step 2: the routes are on the map and in the panel, without their weather.
  await sendLine(page, 'Routes')
  await expect(page.locator('.plan-status')).toHaveText(
    `Reading the forecast at ${routesFixture.checkpoints} checkpoints`,
  )
  await expect(page.getByRole('status')).toContainText('Step 2 of 2. 3 routes found')
  await expect(page.locator('.plan-steps .done')).toHaveCount(1)
  await expect(page.locator('.route-card.pending')).toHaveCount(3)
  await expect(page.locator('.route-card.pending').first()).toContainText('2 h 24 min · 120 mi')
  await expect(page.getByLabel('Forecast hour')).toBeDisabled()
  await expect.poll(async () => (await debugState(page)).previewFeatures).toBe(3)
  const found = await debugState(page)
  expect(found.routeFeatures).toBe(0)
  expect(found.placePins).toEqual(['origin', 'destination'])
  // The panel has brought the wait to its top, ready for the plan to take its place.
  const topOf = (selector: string) =>
    page.evaluate((query) => {
      const panel = document.querySelector('.panel-content')!.getBoundingClientRect()
      return Math.round(document.querySelector(query)!.getBoundingClientRect().top - panel.top)
    }, selector)
  await expect.poll(() => topOf('.plan-wait')).toBe(12)

  // The plan takes the place of the wait. The camera was set for it already.
  await sendLine(page, 'Plan')
  await expect(page.locator('button.route-card')).toHaveCount(3)
  await expect(page.getByRole('status')).toBeEmpty()
  await expect(page.locator('.route-card.pending')).toHaveCount(0)
  await expect(mapView(page)).toHaveAttribute('data-route-count', '3')
  const planned = await debugState(page)
  expect(planned.previewFeatures).toBe(0)
  expect(planned.routeFeatures).toBeGreaterThan(0)
  expect(planned.zoom).toBeCloseTo(found.zoom, 5)
  expect(planned.center[0]).toBeCloseTo(found.center[0], 5)
  expect(planned.center[1]).toBeCloseTo(found.center[1], 5)
  // Nor did the panel move: the results are where the wait was.
  expect(await topOf('.results')).toBe(12)
})

test('a failure after the routes were found takes them off the map again', async ({ page }) => {
  await holdPlanStream(page, {
    event: 'error',
    error: {
      code: 'weather_unavailable',
      message: 'The weather service is unavailable right now. Please try again shortly.',
      details: {},
      retry_after_s: null,
    },
  })
  await openApp(page)
  await fillPlaces(page)
  await page.getByRole('button', { name: 'Plan trip' }).click()
  await sendLine(page, 'Routes')
  await expect.poll(async () => (await debugState(page)).previewFeatures).toBe(3)

  await sendLine(page, 'Plan')

  await expect(page.getByRole('alert')).toContainText('The weather service is unavailable')
  await expect(page.locator('.route-card')).toHaveCount(0)
  await expect(page.getByLabel('Forecast hour')).toHaveCount(0)
  const state = await debugState(page)
  expect(state.previewFeatures).toBe(0)
  // The two places are still pinned, ready for another try.
  expect(state.placePins).toEqual(['origin', 'destination'])
  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
})
