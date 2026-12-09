import { expect, test } from '@playwright/test'
import { mapView, openApp, planTrip } from './helpers'

test.use({ viewport: { width: 390, height: 844 } })

test('on a phone the map and the forecast slider are on screen together', async ({ page }) => {
  await openApp(page)
  await planTrip(page)

  const slider = page.getByLabel('Forecast hour')
  await expect(slider).toBeInViewport({ ratio: 1 })
  await expect(mapView(page)).toBeInViewport({ ratio: 0.9 })
  // The page itself never scrolls: the panel under the map scrolls inside itself.
  const overflow = await page.evaluate(() => ({
    sideways: document.documentElement.scrollWidth > window.innerWidth,
    down: document.documentElement.scrollHeight > window.innerHeight,
  }))
  expect(overflow).toEqual({ sideways: false, down: false })

  await slider.focus()
  await page.keyboard.press('ArrowRight')
  await expect(mapView(page)).toHaveAttribute('data-heatmap-hour', '1')
})

test('the panel under the map folds away and opens again', async ({ page }) => {
  await openApp(page)
  const mapHeight = async () => (await mapView(page).boundingBox())!.height
  const open = await mapHeight()

  await page.getByRole('button', { name: 'Hide trip details' }).click()
  await expect(page.getByRole('button', { name: 'Plan trip' })).toBeHidden()
  await expect.poll(mapHeight).toBeGreaterThan(open + 200)

  await page.getByRole('button', { name: 'Show trip details' }).click()
  await expect(page.getByRole('button', { name: 'Plan trip' })).toBeVisible()
})

test('every result can be scrolled to and used inside the panel', async ({ page }) => {
  await openApp(page)
  await planTrip(page)

  const lastCard = page.locator('.route-card').last()
  await lastCard.scrollIntoViewIfNeeded()
  await lastCard.click()
  await expect(mapView(page)).toHaveAttribute('data-selected-route', 'C')

  const row = page.locator('.checkpoint-wrap tbody tr').nth(1)
  await row.scrollIntoViewIfNeeded()
  await row.click()
  await expect(page.locator('.maplibregl-popup-content')).toContainText('Route C · mile 25')
})
