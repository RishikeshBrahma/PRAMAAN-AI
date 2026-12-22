import { defineConfig } from 'vitest/config'
import { loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { parsePublicEnv } from './src/config/public-env'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const publicConfig = Object.fromEntries(
    ['VITE_DATA_MODE', 'VITE_API_BASE_URL', 'VITE_SUPABASE_URL', 'VITE_SUPABASE_ANON_KEY']
      .filter((key) => env[key] !== undefined)
      .map((key) => [key, env[key]]),
  )
  const validatedConfig = parsePublicEnv(publicConfig)
  const browserConfig = validatedConfig.VITE_DATA_MODE === 'live'
    ? validatedConfig : { VITE_DATA_MODE: 'mock' }
  return {
    envPrefix: [],
    define: { __PUBLIC_CONFIG__: JSON.stringify(browserConfig) },
    plugins: [react(), tailwindcss()],
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
    },
  }
})
