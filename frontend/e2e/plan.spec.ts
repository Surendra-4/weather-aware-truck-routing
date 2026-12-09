import { expect, test, type Page } from '@playwright/test'
import {
  apiError,
  fillPlaces,
  json,
  mapView,
  openApp,
  placeInput,
  planFixture,
  planTrip,
} from './helpers'

const submit = (page: Page) => page.getByRole('button', { name: 'Plan trip' }).click()

test('submitting shows a loading state, then the recommendation, notices and one card per route', async ({
  page,
}) => {
  await openApp(page)
  // Hold the plan back so the loading state can be seen.
  let release = () => {}
  const held = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/plan', async (route) => {
    await held
    await route.fulfill(json(planFixture))
  })

  await fillPlaces(page)
  await submit(page)
  await expect(page.getByRole('status')).toContainText('Finding truck routes')
  await expect(page.getByRole('button', { name: 'Planning…' })).toBeDisabled()
  release()

  await expect(page.locator('.route-card')).toHaveCount(3)
  await expect(page.locator('.recommendation h2')).toHaveText(planFixture.recommendation.headline)
  for (const reason of planFixture.recommendation.reasons) {
    await expect(page.locator('.recommendation')).toContainText(reason)
  }
  await expect(page.getByLabel('Notices')).toContainText(
    'ETAs assume continuous driving with no rest breaks.',
  )
  // The form is still there, so one value can be changed and the trip planned again.
  await expect(placeInput(page, 'Origin')).toHaveValue(planFixture.trip.origin.label)
  await expect(page.getByRole('button', { name: 'Plan trip' })).toBeEnabled()
})

test('every route shows time and distance; the selected one adds arrival, miles and average risk', async ({
  page,
}) => {
  await openApp(page)
  await planTrip(page)

  const card = page.locator('.route-card', { hasText: 'Route B' })
  await expect(card).toContainText('2 h 12 min')
  await expect(card).toContainText('110 mi')
  // The rest belongs to the selected route.
  await card.click()
  await expect(card).toContainText('Arrives')
  await expect(card).toContainText('Low 85 mi')
  await expect(card).toContainText('Severe 25 mi')
  await expect(card).toContainText('Avg risk 0.68 (0–4)')
  await expect(page.locator('.route-card', { hasText: 'Recommended' })).toContainText('Route C')
})

test('the checkpoint table shows wind and gust, and marks a level raised by a load rule', async ({
  page,
}) => {
  await openApp(page)
  await planTrip(page)
  await page.locator('.route-card', { hasText: 'Route B' }).click()

  const table = page.getByLabel('Checkpoints on route B')
  await expect(table.locator('thead')).toContainText('Wind / gust mph')
  const severe = table.locator('tbody tr', { hasText: 'Severe' })
  await expect(severe).toContainText('40 / 42')
  await expect(severe.locator('.load-rule')).toHaveText('L3')
})

test('a stepped-up sampling interval and a missing route are both explained', async ({ page }) => {
  await openApp(page)
  const reason =
    "This trip's route options total 8,817 miles, so weather is sampled every 25 miles instead of 10. " +
    'The free weather service limits how many points one trip can use.'
  const warning = 'Only 2 distinct route(s) were found for this trip.'
  const twoRoutes = {
    ...planFixture,
    routes: planFixture.routes.filter((route) => route.id !== 'A'),
    sampling: { requested_interval_mi: 10, interval_mi: 25, adjusted: true, reason },
    warnings: [warning],
  }
  await page.route('**/api/plan', (route) => route.fulfill(json(twoRoutes)))

  await fillPlaces(page)
  await submit(page)

  await expect(page.locator('.route-card')).toHaveCount(2)
  await expect(mapView(page)).toHaveAttribute('data-route-count', '2')
  await expect(page.getByLabel('Notices')).toContainText(reason)
  await expect(page.getByLabel('Notices')).toContainText(warning)
})

test('a provider failure shows its message and Retry sends the same trip again', async ({
  page,
}) => {
  await openApp(page)
  const message = 'The routing service is unavailable right now. Please try again shortly.'
  let calls = 0
  await page.route('**/api/plan', (route) => {
    calls += 1
    return route.fulfill(
      calls === 1 ? apiError(502, 'routing_unavailable', message) : json(planFixture),
    )
  })

  await fillPlaces(page)
  await submit(page)
  await expect(page.getByRole('alert')).toContainText(message)
  // Nothing typed is lost.
  await expect(placeInput(page, 'Destination')).toHaveValue(planFixture.trip.destination.label)

  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.locator('.route-card')).toHaveCount(3)
  await expect(page.getByRole('alert')).toHaveCount(0)
  expect(calls).toBe(2)
})

test('a busy provider is retried once by itself after a countdown', async ({ page }) => {
  await openApp(page)
  const message = 'The weather service is busy. Please try again shortly.'
  let calls = 0
  await page.route('**/api/plan', (route) => {
    calls += 1
    return route.fulfill(
      calls === 1
        ? apiError(503, 'weather_rate_limited', message, { retry_after_s: 2 })
        : json(planFixture),
    )
  })

  await fillPlaces(page)
  await submit(page)
  await expect(page.getByRole('alert')).toContainText(message)
  await expect(page.getByRole('alert')).toContainText(/Trying again in \d s/)

  await expect(page.locator('.route-card')).toHaveCount(3, { timeout: 10_000 })
  expect(calls).toBe(2)
})

test('if the automatic retry fails too, the error stays with a Retry button', async ({ page }) => {
  await openApp(page)
  const message = 'The routing service is busy. Please try again in a minute.'
  await page.route('**/api/plan', (route) =>
    route.fulfill(apiError(503, 'routing_rate_limited', message, { retry_after_s: 1 })),
  )

  await fillPlaces(page)
  await submit(page)

  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible({ timeout: 10_000 })
  await expect(page.getByRole('alert')).toContainText(message)
})

for (const [status, code, message] of [
  [400, 'same_location', 'Origin and destination are the same place.'],
  [422, 'no_route_found', 'No truck route was found between these places.'],
  [
    422,
    'route_too_long',
    'This trip is too long to plan. The limit is 6,000 miles or 96 hours of driving.',
  ],
  [429, 'rate_limited', 'Too many requests. Please wait a moment and try again.'],
  [500, 'internal_error', 'Something went wrong on our side. Please try again.'],
  [
    502,
    'weather_unavailable',
    'The weather service is unavailable right now. Please try again shortly.',
  ],
  [504, 'upstream_timeout', 'A data provider took too long to answer. Please try again.'],
] as const) {
  test(`the server's message for ${code} is shown as it is`, async ({ page }) => {
    await openApp(page)
    await page.route('**/api/plan', (route) => route.fulfill(apiError(status, code, message)))

    await fillPlaces(page)
    await submit(page)

    await expect(page.getByRole('alert')).toContainText(message)
    await expect(page.locator('.route-card')).toHaveCount(0)
  })
}

test("a field the server rejects is marked with the server's message", async ({ page }) => {
  await openApp(page)
  await page.route('**/api/plan', (route) =>
    route.fulfill(
      apiError(400, 'invalid_request', 'Please check the highlighted fields.', {
        details: { depart_at: 'Departure cannot be more than 10 days ahead.' },
      }),
    ),
  )

  await fillPlaces(page)
  await submit(page)

  await expect(page.getByRole('alert')).toContainText('Please check the highlighted fields.')
  await expect(page.getByLabel('Departure')).toHaveAttribute('aria-invalid', 'true')
  await expect(page.locator('#depart-error')).toHaveText(
    'Departure cannot be more than 10 days ahead.',
  )
})

test('with no server at all, the page says it could not be reached', async ({ page }) => {
  await openApp(page)
  await page.route('**/api/plan', (route) => route.abort('connectionrefused'))

  await fillPlaces(page)
  await submit(page)

  await expect(page.getByRole('alert')).toContainText(
    'Could not reach the server. Check your connection and try again.',
  )
})
