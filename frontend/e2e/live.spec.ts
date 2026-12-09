import { expect, test, type Page } from '@playwright/test'

// Runs against the deployed site with real providers:
//   E2E_BASE_URL=https://<app-domain> npm run e2e:live
// It reads only the page itself, because the live build has no test hook.

async function choosePlace(page: Page, label: string, text: string): Promise<void> {
  const input = page.getByRole('combobox', { name: label })
  await input.pressSequentially(text, { delay: 40 })
  await page.getByRole('option').first().click()
  await expect(input).not.toHaveValue(text)
}

test('@live a real trip is planned, drawn and animated on the hosted site', async ({ page }) => {
  test.setTimeout(120_000)
  const map = page.locator('.map-view')

  await page.goto('/')
  await expect(page).toHaveTitle('Weather-Aware Truck Routing')
  await expect(map).toHaveAttribute('data-map-ready', 'true', { timeout: 30_000 })
  // The real base map brings the land's natural colours, and they are drawn.
  await expect(map).toHaveAttribute('data-earth', 'true')

  await choosePlace(page, 'Origin', 'Chicago')
  await choosePlace(page, 'Destination', 'Denver')
  await page.getByRole('button', { name: 'Plan trip' }).click()

  // The wait names its step. Then routes, checkpoints and a recommendation
  // arrive together or not at all.
  await expect(page.getByRole('status')).toContainText(/Finding truck routes|Reading the forecast/)
  const cards = page.locator('button.route-card')
  await expect(cards.first()).toBeVisible({ timeout: 60_000 })
  await expect(page.locator('.api-error')).toHaveCount(0)
  const routeCount = await cards.count()
  expect(routeCount).toBeGreaterThanOrEqual(1)
  await expect(map).toHaveAttribute('data-route-count', String(routeCount))
  await expect(page.locator('.route-badge')).toHaveCount(routeCount)
  await expect(page.locator('.recommendation h2')).toContainText('Route')
  expect(await page.locator('.checkpoint-wrap tbody tr').count()).toBeGreaterThan(2)

  // The heatmap follows, and the slider drives it.
  const slider = page.getByLabel('Forecast hour')
  await expect(slider).toBeEnabled({ timeout: 30_000 })
  expect(Number(await map.getAttribute('data-heatmap-points'))).toBeGreaterThan(0)
  await slider.focus()
  for (let step = 0; step < 12; step += 1) await page.keyboard.press('ArrowRight')
  await expect(map).toHaveAttribute('data-heatmap-hour', '12')
  await expect(page.locator('.forecast-head strong')).toContainText('+12 h')

  // A table row opens that checkpoint on the map with its raw values.
  await page.locator('.checkpoint-wrap tbody tr').nth(1).click()
  const popup = page.locator('.maplibregl-popup-content')
  await expect(popup).toContainText('Gust')
  await expect(popup).toContainText('Set by:')
})
