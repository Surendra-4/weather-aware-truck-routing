import { test, expect } from '@playwright/test'

test('loads the planner shell and map', async ({ page }) => {
  await page.route('**/api/health', async route => route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ status: 'ok', time: new Date().toISOString() }) }))
  await page.goto('/')
  await expect(page.getByText('TrailReady')).toBeVisible()
  await expect(page.locator('[data-map-ready="true"]')).toBeVisible()
})
