import { expect, test } from '@playwright/test'
import { json, openApp, placeInput, planFixture } from './helpers'

test('suggestions can be chosen with the keyboard alone', async ({ page }) => {
  await openApp(page)
  const origin = placeInput(page, 'Origin')

  await origin.pressSequentially('fix')
  await expect(origin).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('option')).toHaveCount(2)
  // The first option is highlighted; Arrow Down moves to the second and wraps round.
  await expect(page.getByRole('option').nth(0)).toHaveAttribute('aria-selected', 'true')
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('option').nth(1)).toHaveAttribute('aria-selected', 'true')
  await expect(origin).toHaveAttribute('aria-activedescendant', 'origin-option-1')
  await page.keyboard.press('ArrowUp')
  await page.keyboard.press('Enter')

  await expect(origin).toHaveValue(planFixture.trip.origin.label)
  await expect(origin).toHaveAttribute('aria-expanded', 'false')
})

test('leaving a field never picks a place by itself, and Escape closes the list', async ({
  page,
}) => {
  await openApp(page)
  const origin = placeInput(page, 'Origin')

  await origin.pressSequentially('fix')
  await expect(page.getByRole('option')).toHaveCount(2)
  await page.keyboard.press('Escape')
  await expect(page.getByRole('listbox')).toHaveCount(0)

  await origin.pressSequentially('ture')
  await page.keyboard.press('Tab')
  await expect(origin).toHaveValue('fixture')
})

test('the list shows that it is searching instead of an answer for earlier text', async ({
  page,
}) => {
  await openApp(page)
  // Suggestions that take a while, labelled with the text they answer.
  await page.route('**/api/geocode/suggest**', async (route) => {
    const query = new URL(route.request().url()).searchParams.get('q')
    await new Promise((resolve) => setTimeout(resolve, 600))
    await route
      .fulfill(
        json({
          query,
          source: 'photon',
          results: [{ label: `Answer for ${query}`, lat: 1, lon: 1 }],
        }),
      )
      .catch(() => undefined)
  })
  const origin = placeInput(page, 'Origin')

  // An address: no city begins like this, so the server is asked.
  await origin.pressSequentially('123 ma')
  await expect(page.getByRole('option')).toHaveText('Answer for 123 ma')
  await origin.pressSequentially('in')

  // While the answer for "123 main" is on its way, the old answer, which does
  // not hold that text, is not offered.
  await expect(page.getByRole('listbox')).toContainText('Searching…')
  await expect(page.getByRole('option')).toHaveCount(0)
  await expect(page.getByRole('option')).toHaveText('Answer for 123 main')
})

test('text typed but not picked is resolved to its first suggestion on submit', async ({
  page,
}) => {
  await openApp(page)
  let sent: { origin: { label: string }; destination: { label: string } } | null = null
  await page.route('**/api/plan', (route) => {
    sent = route.request().postDataJSON()
    return route.fulfill(json(planFixture))
  })

  await placeInput(page, 'Origin').fill('fix')
  await placeInput(page, 'Destination').fill('fixture dest')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Plan trip' }).click()

  await expect(page.locator('.route-card')).toHaveCount(3)
  expect(sent!.origin.label).toBe(planFixture.trip.origin.label)
  await expect(placeInput(page, 'Origin')).toHaveValue(planFixture.trip.origin.label)
})

test('missing and impossible values are explained at their fields and nothing is sent', async ({
  page,
}) => {
  await openApp(page)
  let planCalls = 0
  await page.route('**/api/plan', (route) => {
    planCalls += 1
    return route.fulfill(json(planFixture))
  })
  await page.route('**/api/geocode/suggest**', (route) =>
    route.fulfill(json({ query: 'zzz', source: 'photon', results: [] })),
  )

  await placeInput(page, 'Destination').fill('zzzz')
  await page.getByLabel('Load weight (lb)').fill('90000')
  await page.getByLabel('Departure').fill('2020-01-01T08:00')
  await page.getByRole('button', { name: 'Plan trip' }).click()

  await expect(page.locator('#origin-error')).toHaveText('Enter an origin')
  await expect(page.locator('#destination-error')).toHaveText('Choose a place from the list')
  await expect(page.locator('#load-error')).toContainText('0 to 80,000 lb')
  await expect(page.locator('#depart-error')).toHaveText('Departure must be now or later')
  expect(planCalls).toBe(0)
})

test('the request carries the chosen places, a time with a UTC offset, the load and the interval', async ({
  page,
}) => {
  await openApp(page)
  let sent: Record<string, unknown> | null = null
  await page.route('**/api/plan', (route) => {
    sent = route.request().postDataJSON()
    return route.fulfill(json(planFixture))
  })

  await placeInput(page, 'Origin').pressSequentially('fix')
  await page.getByRole('option').nth(0).click()
  await placeInput(page, 'Destination').pressSequentially('fix')
  await page.getByRole('option').nth(1).click()
  await page.getByLabel('Load weight (lb)').fill('42000')
  await page.getByText('10 miles').click()
  await page.getByRole('button', { name: 'Plan trip' }).click()
  await expect(page.locator('.route-card')).toHaveCount(3)

  expect(sent).toMatchObject({
    origin: planFixture.trip.origin,
    destination: planFixture.trip.destination,
    load_lb: 42000,
    interval_mi: 10,
  })
  expect(String(sent!.depart_at)).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00[+-]\d{2}:\d{2}$/)
})

test('cities appear with each keystroke, largest first, and the server is not asked', async ({
  page,
}) => {
  await openApp(page)
  let searches = 0
  page.on('request', (request) => {
    if (request.url().includes('/api/geocode/suggest')) searches += 1
  })
  const origin = placeInput(page, 'Origin')

  // Two letters are enough for a city.
  await origin.pressSequentially('ch')
  await expect(page.getByRole('option').first()).toHaveText('Chicago, Illinois, United States')
  await origin.pressSequentially('ic')
  await expect(page.getByRole('option')).toHaveCount(6)
  const first = page.getByRole('option').first()
  await expect(first).toHaveText('Chicago, Illinois, United States')
  // The name is set apart from where the place is.
  await expect(first.locator('b')).toHaveText('Chicago')

  await first.click()
  await expect(origin).toHaveValue('Chicago, Illinois, United States')
  await expect(page.locator('.place-pin-origin')).toBeVisible()
  // The list of six was full of cities the whole time, so nothing was searched for.
  await page.waitForTimeout(600)
  expect(searches).toBe(0)
})

test('a state typed after a name tells two cities apart, and accents need not be typed', async ({
  page,
}) => {
  await openApp(page)
  const origin = placeInput(page, 'Origin')

  await origin.fill('springfield mo')
  await expect(page.getByRole('option').first()).toHaveText('Springfield, Missouri, United States')
  await origin.fill('montreal')
  await expect(page.getByRole('option').first()).toHaveText('Montréal, Quebec, Canada')
})

test('typed city names are planned with, without a search, when nothing was picked', async ({
  page,
}) => {
  await openApp(page)
  const planned = page.waitForRequest('**/api/plan')

  await placeInput(page, 'Origin').fill('chicago')
  await placeInput(page, 'Destination').fill('denver')
  await page.getByRole('button', { name: 'Plan trip' }).click()

  const body = (await planned).postDataJSON()
  expect(body.origin.label).toBe('Chicago, Illinois, United States')
  expect(body.destination.label).toBe('Denver, Colorado, United States')
  expect(body.origin.lat).toBeCloseTo(41.85, 1)
})
