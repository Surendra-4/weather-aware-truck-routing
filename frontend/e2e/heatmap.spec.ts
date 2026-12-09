import { expect, test, type Page } from '@playwright/test'
import {
  debugState,
  heatmapFixture,
  mapView,
  nextFrame,
  openApp,
  planFixture,
  planTrip,
} from './helpers'

const cells = planFixture.heatmap.points.length
const atHour = (hour: number) => heatmapFixture.severity.map((row) => row[hour])

async function weights(page: Page): Promise<number[]> {
  return (await debugState(page)).heatmapWeights
}

function expectClose(actual: number[], expected: number[]): void {
  expect(actual).toHaveLength(expected.length)
  actual.forEach((value, index) => expect(value).toBeCloseTo(expected[index], 6))
}

test.beforeEach(async ({ page }) => {
  await openApp(page)
  await planTrip(page)
})

test('the heatmap has one point per grid cell and sits under the routes', async ({ page }) => {
  const state = await debugState(page)

  expect(state.heatFeatures).toBe(cells)
  expect(state.layers.indexOf('heatmap')).toBe(0)
  expect(state.heatmapVisible).toBe(true)
  // Hour 0 is drawn as soon as the heatmap arrives.
  expectClose(state.heatmapWeights, atHour(0))
})

test('setHour shows that hour, and blends between whole hours', async ({ page }) => {
  await page.evaluate(() => window.__truckMap!.setHour(10))
  await nextFrame(page)
  expectClose(await weights(page), atHour(10))
  await expect(mapView(page)).toHaveAttribute('data-heatmap-hour', '10')

  await page.evaluate(() => window.__truckMap!.setHour(12.5))
  await nextFrame(page)
  const halfway = atHour(12).map((value, index) => (value + atHour(13)[index]) / 2)
  expectClose(await weights(page), halfway)

  // Hours outside 0 to 48 clamp to the ends.
  await page.evaluate(() => window.__truckMap!.setHour(99))
  await nextFrame(page)
  expectClose(await weights(page), atHour(48))
})

test('the slider moves the heatmap and its label', async ({ page }) => {
  const slider = page.getByLabel('Forecast hour')
  await expect(slider).toBeEnabled()
  const before = await weights(page)

  await slider.focus()
  for (let step = 0; step < 21; step += 1) await page.keyboard.press('ArrowRight')

  await expect(mapView(page)).toHaveAttribute('data-heatmap-hour', '21')
  await expect(page.locator('.forecast-head strong')).toContainText('+21 h')
  await nextFrame(page)
  const after = await weights(page)
  expectClose(after, atHour(21))
  expect(after).not.toEqual(before)
})

test('the heatmap can be switched off and on', async ({ page }) => {
  const toggle = page.getByLabel('Show heatmap')

  await toggle.uncheck()
  expect((await debugState(page)).heatmapVisible).toBe(false)

  await toggle.check()
  expect((await debugState(page)).heatmapVisible).toBe(true)
})

test('a new plan shows its heatmap again, as its ticked box says', async ({ page }) => {
  const toggle = page.getByLabel('Show heatmap')
  await toggle.uncheck()
  expect((await debugState(page)).heatmapVisible).toBe(false)

  // The same trip planned once more. The slider starts afresh, ticked.
  await page.getByRole('button', { name: 'Plan trip' }).click()
  await expect(mapView(page)).toHaveAttribute('data-heatmap-points', String(cells))

  await expect(page.getByLabel('Show heatmap')).toBeChecked()
  expect((await debugState(page)).heatmapVisible).toBe(true)
})

test('play advances the forecast, pause holds it, and moving the slider stops playback', async ({
  page,
}) => {
  const hour = async () => Number(await mapView(page).getAttribute('data-heatmap-hour'))

  await page.getByRole('button', { name: 'Play forecast' }).click()
  await expect.poll(hour).toBeGreaterThanOrEqual(2)

  await page.getByRole('button', { name: 'Pause' }).click()
  const paused = (await debugState(page)).heatmapHour
  await page.waitForTimeout(400)
  expect((await debugState(page)).heatmapHour).toBe(paused)

  await page.getByRole('button', { name: 'Play forecast' }).click()
  await page.getByLabel('Forecast hour').focus()
  await page.keyboard.press('ArrowLeft')
  await expect(page.getByRole('button', { name: 'Play forecast' })).toBeVisible()
})

test('playback stops by itself at hour 48', async ({ page }) => {
  const slider = page.getByLabel('Forecast hour')
  await slider.focus()
  await page.keyboard.press('End')
  await page.keyboard.press('ArrowLeft')
  await expect(mapView(page)).toHaveAttribute('data-heatmap-hour', '47')

  await page.getByRole('button', { name: 'Play forecast' }).click()

  await expect(mapView(page)).toHaveAttribute('data-heatmap-hour', '48')
  await expect(page.getByRole('button', { name: 'Play forecast' })).toBeVisible()
  await expect(page.locator('.forecast-head strong')).toContainText('+48 h')
})

test('however often the hour changes, the heatmap is redrawn once per frame', async ({ page }) => {
  const updates = await page.evaluate(async () => {
    const map = window.__truckMap!
    await new Promise((resolve) => requestAnimationFrame(resolve))
    const before = map.debugState().heatmapUpdates
    // A fast drag: many hour changes inside a single frame.
    for (let hour = 1; hour <= 30; hour += 1) map.setHour(hour)
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
    return map.debugState().heatmapUpdates - before
  })

  expect(updates).toBe(1)
  expectClose(await weights(page), atHour(30))
})

test('sweeping the slider costs the page almost nothing per frame', async ({ page }, testInfo) => {
  // One setHour per animation frame from hour 0 to 48 in quarter-hour steps.
  const result = await page.evaluate(async () => {
    const longTasks: number[] = []
    const observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) longTasks.push(entry.duration)
    })
    observer.observe({ entryTypes: ['longtask'] })
    const map = window.__truckMap!
    const before = map.debugState().heatmapUpdates
    for (let hour = 0; hour <= 48; hour += 0.25) {
      map.setHour(hour)
      await new Promise((resolve) => requestAnimationFrame(resolve))
    }
    await new Promise((resolve) => setTimeout(resolve, 100))
    observer.disconnect()
    const state = map.debugState()
    return { longTasks, meanApplyMs: state.meanApplyMs, updates: state.heatmapUpdates - before }
  })

  const longest = Math.max(0, ...result.longTasks)
  testInfo.annotations.push({
    type: 'heatmap frame cost',
    description:
      `${result.updates} updates, mean ${result.meanApplyMs.toFixed(3)} ms each, ` +
      `longest task ${longest.toFixed(0)} ms`,
  })
  // The limit is 4 ms per update on a GPU and 12 ms with software GL.
  // This is the time our own code takes, so the stricter one holds everywhere.
  expect(result.meanApplyMs).toBeLessThan(4)
  // Long tasks depend on how fast the test machine draws with software GL, so
  // they are recorded above rather than asserted.
  expect(result.updates).toBeGreaterThan(150)
})
