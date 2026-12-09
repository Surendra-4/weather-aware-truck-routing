import { expect, test } from '@playwright/test'
import { clickMapAt, debugState, mapView, openApp, planFixture, planTrip, route } from './helpers'

const segmentCount = planFixture.routes.reduce((sum, item) => sum + item.segments.length, 0)
const checkpointCount = planFixture.routes.reduce((sum, item) => sum + item.checkpoints.length, 0)

test.beforeEach(async ({ page }) => {
  await openApp(page)
  await planTrip(page)
})

test('a plan draws every segment and checkpoint, with the recommended route selected', async ({
  page,
}) => {
  const recommended = planFixture.recommendation.route_id
  await expect(mapView(page)).toHaveAttribute('data-route-count', '3')
  await expect(mapView(page)).toHaveAttribute('data-selected-route', recommended)
  await expect(page.locator('.route-card.selected .route-id')).toHaveText(recommended)

  const state = await debugState(page)
  // Bottom to top: the heatmap, then lines, then checkpoints.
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
  expect(state.routeFeatures).toBe(segmentCount)
  expect(state.checkpointFeatures).toBe(checkpointCount)
  expect(state.selectedFilter).toEqual(['==', ['get', 'route_id'], recommended])
  expect(state.unselectedFilter).toEqual(['!=', ['get', 'route_id'], recommended])

  // The camera has moved from the default view to the routes.
  const [west, south, east, north] = route(recommended).bbox
  expect(state.center[0]).toBeGreaterThan(west)
  expect(state.center[0]).toBeLessThan(east)
  expect(state.center[1]).toBeGreaterThan(south)
  expect(state.center[1]).toBeLessThan(north)

  // The selected route is really drawn, not only present in the source.
  await expect
    .poll(async () => (await debugState(page)).renderedSelectedFeatures)
    .toBeGreaterThan(0)
})

test('origin and destination pins and one badge per route are on the map', async ({ page }) => {
  await expect(page.locator('.place-pin')).toHaveCount(2)
  await expect(page.locator('.route-badge')).toHaveCount(3)
  await expect(page.locator('.route-badge[data-route-id="B"]')).toContainText('2 h 12 min')
  await expect(page.locator('.route-badge[data-route-id="B"]')).toContainText('110 mi')
  await expect(page.locator('.route-badge.selected')).toHaveAttribute(
    'data-route-id',
    planFixture.recommendation.route_id,
  )
})

test('clicking a route card selects that route on the map and in the table', async ({ page }) => {
  await page.locator('.route-card', { hasText: 'Route B' }).click()

  await expect(mapView(page)).toHaveAttribute('data-selected-route', 'B')
  await expect(page.locator('.checkpoint-wrap tbody tr')).toHaveCount(route('B').checkpoints.length)
  const state = await debugState(page)
  expect(state.selectedFilter).toEqual(['==', ['get', 'route_id'], 'B'])
  await expect(page.locator('.route-badge.selected')).toHaveAttribute('data-route-id', 'B')
})

test('clicking a route badge selects that route in the side panel too', async ({ page }) => {
  await page.locator('.route-badge[data-route-id="A"]').click()

  await expect(mapView(page)).toHaveAttribute('data-selected-route', 'A')
  await expect(page.locator('.route-card.selected .route-id')).toHaveText('A')
})

test('clicking a route line on the map selects that route', async ({ page }) => {
  // The middle of route A, where it bows away from the other two.
  const middle = route('A').segments[0].coordinates
  const [lon, lat] = middle[Math.floor(middle.length / 2)]
  await clickMapAt(page, lon, lat)

  await expect(mapView(page)).toHaveAttribute('data-selected-route', 'A')
  await expect(page.locator('.route-card.selected .route-id')).toHaveText('A')
})

test('clicking a checkpoint on the map opens its popup with the raw values', async ({ page }) => {
  const severe = route('B').checkpoints.find((checkpoint) => checkpoint.risk.level === 'severe')!
  await clickMapAt(page, severe.lon, severe.lat)

  // The checkpoint is on route B, so that route becomes the selected one.
  await expect(mapView(page)).toHaveAttribute('data-selected-route', 'B')
  await expect(mapView(page)).toHaveAttribute('data-popup-checkpoint', `B:${severe.index}`)
  const popup = page.locator('.maplibregl-popup-content')
  await expect(popup).toContainText(`Route B · mile ${severe.mile}`)
  await expect(popup).toContainText('ETA')
  await expect(popup).toContainText(`${severe.weather.wind_mph.toFixed(1)} mph`)
  await expect(popup).toContainText(`${severe.weather.gust_mph.toFixed(1)} mph`)
  await expect(popup).toContainText('Rain')
  await expect(popup).toContainText('Snow')
  await expect(popup).toContainText('Severe')
  // 42 mph on a 42,000 lb load is Severe only because of the assignment's load rule.
  await expect(popup).toContainText('Set by: wind (load rule L3)')
})

test('clicking a table row opens that checkpoint, and changing route closes it', async ({
  page,
}) => {
  const selected = planFixture.recommendation.route_id
  await page.locator('.checkpoint-wrap tbody tr').nth(2).click()

  await expect(mapView(page)).toHaveAttribute('data-popup-checkpoint', `${selected}:2`)
  await expect(page.locator('.maplibregl-popup-content')).toContainText(
    `Route ${selected} · mile ${route(selected).checkpoints[2].mile}`,
  )

  await page.locator('.route-card', { hasText: 'Route A' }).click()
  await expect(page.locator('.maplibregl-popup')).toHaveCount(0)
})
