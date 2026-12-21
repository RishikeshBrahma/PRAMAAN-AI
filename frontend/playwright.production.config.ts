import { defineConfig, type PlaywrightTestConfig } from '@playwright/test'

type Engine = 'chromium' | 'firefox' | 'webkit'
const engines = (process.env.PW_ENGINES ?? 'chromium,firefox,webkit').split(',') as Engine[]
if (engines.some((name) => !['chromium', 'firefox', 'webkit'].includes(name))) throw new Error('Invalid browser engine')
const projects: PlaywrightTestConfig['projects'] = engines.map((name) => ({ name, use: { browserName: name } }))
const port = Number(process.env.PW_PREVIEW_PORT ?? 4173)
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid preview port')
const baseURL = 'http://127.0.0.1:' + port

export default defineConfig({
  testDir: './qa',
  timeout: 180_000,
  fullyParallel: true,
  workers: 3,
  projects,
  use: { baseURL },
  webServer: {
    command: 'npm run preview -- --host 127.0.0.1 --port ' + port + ' --strictPort',
    url: baseURL,
    reuseExistingServer: false,
  },
})
