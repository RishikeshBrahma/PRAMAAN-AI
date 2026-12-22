import { defineConfig } from '@playwright/test'

// The local runner owns Vite's lifecycle on Windows.
export default defineConfig({
  testDir: './tests', testMatch: ['management.spec.ts', 'competition-worker.spec.ts'], workers: 1, timeout: 120000,
  use: { baseURL: 'http://127.0.0.1:5176', channel: 'chrome', viewport: { width: 1440, height: 900 } },
})
