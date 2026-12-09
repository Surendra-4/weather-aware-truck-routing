import { expect, test, type Page } from '@playwright/test'

// Takes the pictures used in README.md and docs/WALKTHROUGH.md from a running
// site with real providers:
//   E2E_BASE_URL=https://<app-domain> npm run e2e:docs
// It plans one real trip per screen size, so it stays far below any request limit.

const OUT = '../docs/screenshots'

test.use({ timezoneId: 'America/Chicago', locale: 'en-US' })

async function choosePlace(page: Page, label: string, text: string): Promise<void> {
  const input = page.getByRole('combobox', { name: label })
  await input.pressSequentially(text, { delay: 40 })
  await page.getByRole('option').first().click()
}

async function planChicagoToDenver(page: Page, waiting?: string): Promise<void> {
  await choosePlace(page, 'Origin', 'Chicago')
  await choosePlace(page, 'Destination', 'Denver')
  await page.getByLabel('Load weight (lb)').fill('42000')
  await page.getByRole('button', { name: 'Plan trip' }).click()
  if (waiting) {
    // The wait, a moment in: the two places pinned and the first step under way.
    await expect(page.getByRole('status')).toBeVisible()
    await page.waitForTimeout(1_200)
    await page.screenshot({ path: waiting })
  }
  await expect(page.locator('button.route-card').first()).toBeVisible({ timeout: 90_000 })
  await expect(page.getByLabel('Forecast hour')).toBeEnabled({ timeout: 40_000 })
  // Let the basemap tiles and the camera settle before the picture.
  await page.waitForTimeout(5_000)
}

async function moveSlider(page: Page, hours: number): Promise<void> {
  await page.getByLabel('Forecast hour').focus()
  for (let step = 0; step < hours; step += 1) await page.keyboard.press('ArrowRight')
  await page.waitForTimeout(1_500)
}

test('@docs desktop: form, results, a checkpoint and the heatmap', async ({ page }) => {
  test.setTimeout(240_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await expect(page.locator('.map-view')).toHaveAttribute('data-map-ready', 'true', {
    timeout: 30_000,
  })
  await page.waitForTimeout(2_000)
  await page.screenshot({ path: `${OUT}/01-form.png` })

  await planChicagoToDenver(page, `${OUT}/07-waiting.png`)
  await page.screenshot({ path: `${OUT}/02-results.png` })

  // Open the first checkpoint that is not Low, or the second row if the weather is calm.
  const rows = page.locator('.checkpoint-wrap tbody tr')
  const notable = rows.filter({ hasText: /Moderate|High|Severe|No Travel/ }).first()
  const row = (await notable.count()) > 0 ? notable : rows.nth(1)
  await row.scrollIntoViewIfNeeded()
  await row.click()
  await expect(page.locator('.maplibregl-popup-content')).toContainText('Set by:')
  await page.waitForTimeout(1_500)
  await page.screenshot({ path: `${OUT}/03-checkpoint.png` })
  await page.locator('.maplibregl-popup-close-button').click()

  await page.screenshot({ path: `${OUT}/04-heatmap-hour-0.png` })
  await moveSlider(page, 24)
  await expect(page.locator('.forecast-head strong')).toContainText('+24 h')
  await page.screenshot({ path: `${OUT}/05-heatmap-hour-24.png` })
})

test('@docs phone: the map, the slider and the panel under them', async ({ page }) => {
  test.setTimeout(240_000)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.locator('.map-view')).toHaveAttribute('data-map-ready', 'true', {
    timeout: 30_000,
  })

  await planChicagoToDenver(page)
  await page.screenshot({ path: `${OUT}/06-phone.png` })
})
