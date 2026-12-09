import { expect, test } from '@playwright/test'
import { debugState, mapView, openApp, planTrip } from './helpers'

test('the map loads a real MapLibre canvas without console errors', async ({ page }) => {
  const errors: string[] = []
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
  page.on('pageerror', (error) => errors.push(String(error)))

  await openApp(page)

  await expect(page.locator('.map-view canvas.maplibregl-canvas')).toBeVisible()
  await expect(mapView(page)).toHaveAttribute('data-route-count', '0')
  await expect(page.locator('.maplibregl-ctrl-zoom-in')).toBeVisible()
  await expect(page.locator('.maplibregl-ctrl-attrib')).toBeAttached()

  const state = await debugState(page)
  expect(state.ready).toBe(true)
  // Before any plan the layers exist and are empty.
  expect(state.layers).toEqual([
    'heatmap',
    'routes-preview-casing',
    'routes-preview',
    'routes-hit',
    'routes-unselected-casing',
    'routes-unselected',
    'routes-selected-casing',
    'routes-selected',
    'checkpoints-unselected',
    'checkpoints-selected',
  ])
  expect(state.routeFeatures).toBe(0)
  expect(errors).toEqual([])
})

test('the page opens with the trip form, the map and the data credits', async ({ page }) => {
  await openApp(page)

  await expect(page).toHaveTitle('Weather-Aware Truck Routing')
  await expect(page.getByRole('heading', { name: 'Weather-Aware Truck Routing' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Plan trip' })).toBeEnabled()
  await expect(page.locator('.attribution')).toContainText('Routes and place search © TomTom')
  await expect(page.locator('.attribution')).toContainText('Place search also by Photon')
  await expect(page.getByRole('link', { name: 'Open-Meteo.com' })).toHaveAttribute(
    'href',
    'https://open-meteo.com/',
  )
  // The city list is GeoNames data, which asks to be named.
  await expect(page.getByRole('link', { name: 'GeoNames' })).toHaveAttribute(
    'href',
    'https://www.geonames.org/',
  )
})

test('the legend names all five levels, and the heatmap ramp once there is a plan', async ({
  page,
}) => {
  await openApp(page)

  const legend = page.getByLabel('Map legend')
  for (const name of ['Low', 'Moderate', 'High', 'Severe', 'No Travel']) {
    await expect(legend).toContainText(name)
  }
  // There is no heatmap to read the ramp against until a trip is planned.
  await expect(legend).not.toContainText('Forecast heatmap')

  await planTrip(page)
  await expect(legend).toContainText('Forecast heatmap')
})
