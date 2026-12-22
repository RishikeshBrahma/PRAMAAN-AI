import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  testMatch: 'authenticated-capture.spec.ts',
  timeout: 30000,
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:5175', channel: 'chrome', viewport: { width: 390, height: 844 },
    launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] } },
  webServer: process.env.QA_EXTERNAL_SERVER ? undefined : {
    command: 'npm run dev -- --port 5175 --strictPort',
    url: 'http://127.0.0.1:5175',
    reuseExistingServer: false,
    timeout: 60000,
    env: { VITE_DATA_MODE: 'live', VITE_API_BASE_URL: 'http://127.0.0.1:5175/api/v1',
      VITE_SUPABASE_URL: 'http://127.0.0.1:5175', VITE_SUPABASE_ANON_KEY: 'sb_publishable_synthetic' },
  },
})
