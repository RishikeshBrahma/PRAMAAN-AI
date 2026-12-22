import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  testMatch: 'phase96-capture.spec.ts',
  use: { baseURL: 'http://127.0.0.1:5174', channel: 'chrome', viewport: { width: 320, height: 800 } },
  webServer: { command: 'npm run dev -- --port 5174 --strictPort', url: 'http://127.0.0.1:5174', reuseExistingServer: false },
})
