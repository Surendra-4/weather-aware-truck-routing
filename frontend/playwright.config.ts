import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: { baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5174', trace: 'retain-on-failure' },
  webServer: process.env.E2E_BASE_URL ? undefined : { command: 'VITE_E2E=1 npm run dev -- --port 5174 --strictPort', port: 5174, reuseExistingServer: true },
})
