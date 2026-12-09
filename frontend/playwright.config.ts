import { defineConfig } from '@playwright/test'

const liveUrl = process.env.E2E_BASE_URL

export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: {
    baseURL: liveUrl || 'http://127.0.0.1:5174',
    trace: 'retain-on-failure',
    launchOptions: {
      // Headless Chromium has no GPU. These flags give MapLibre a software WebGL context.
      args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
    },
  },
  // Against a live site nothing is started. Otherwise the tests run the dev
  // server with VITE_E2E=1: a blank basemap and the window.__truckMap hook.
  webServer: liveUrl
    ? undefined
    : {
        command: 'VITE_E2E=1 npm run dev -- --port 5174 --strictPort',
        port: 5174,
        reuseExistingServer: !process.env.CI,
      },
})
