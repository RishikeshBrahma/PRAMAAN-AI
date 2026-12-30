import { defineConfig } from '@playwright/test'

// Start evaluation.local_workspace and Vite in local mode first (see LOCAL_WORKSPACE.md).
export default defineConfig({
  testDir: './tests', testMatch: 'local-workspace.spec.ts', workers: 1, timeout: 45000,
  use: { baseURL: 'http://127.0.0.1:5189', viewport: { width: 390, height: 844 },
    launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] } },
})
