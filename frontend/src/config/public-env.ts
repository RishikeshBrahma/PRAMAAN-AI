import { z } from 'zod'

const publicEnvSchema = z.object({
  VITE_DATA_MODE: z.enum(['mock', 'local', 'live']).default('mock'),
  VITE_API_BASE_URL: z.string().url().optional(),
  VITE_SUPABASE_URL: z.string().url().optional(),
  VITE_SUPABASE_ANON_KEY: z.string().min(1).optional(),
})
function isPublicKey(key: string): boolean {
  if (key.startsWith('sb_publishable_')) return true
  try {
    const payload: unknown = JSON.parse(
      atob((key.split('.')[1] ?? '').replace(/-/g, '+').replace(/_/g, '/')),
    )
    return (
      typeof payload === 'object' &&
      payload !== null &&
      'role' in payload &&
      payload.role === 'anon'
    )
  } catch {
    return false
  }
}
export function parsePublicEnv(input: Record<string, unknown>) {
  const result = publicEnvSchema.safeParse(input)
  if (!result.success) throw new Error('Invalid public frontend configuration')
  const env = result.data
  if (env.VITE_DATA_MODE === 'local') {
    const url = env.VITE_API_BASE_URL ? new URL(env.VITE_API_BASE_URL) : null
    if (!url || url.origin !== 'http://127.0.0.1:8011' || url.pathname !== '/api/v1' || url.search || url.hash) {
      throw new Error('Local mode requires http://127.0.0.1:8011/api/v1')
    }
    // Hosted auth configuration is never exposed or initialized in local mode.
    delete env.VITE_SUPABASE_URL
    delete env.VITE_SUPABASE_ANON_KEY
  }
  if (env.VITE_SUPABASE_ANON_KEY && !isPublicKey(env.VITE_SUPABASE_ANON_KEY)) {
    throw new Error('Only a public Supabase key is allowed in frontend configuration')
  }
  if (Boolean(env.VITE_SUPABASE_URL) !== Boolean(env.VITE_SUPABASE_ANON_KEY)) {
    throw new Error('Configure both public Supabase values or neither')
  }
  if (env.VITE_DATA_MODE === 'live' &&
      (!env.VITE_API_BASE_URL || !env.VITE_SUPABASE_URL || !env.VITE_SUPABASE_ANON_KEY)) {
    throw new Error('Live mode requires public API and Supabase configuration')
  }
  for (const url of [env.VITE_API_BASE_URL, env.VITE_SUPABASE_URL]) {
    if (!url) continue
    const parsed = new URL(url)
    if (
      parsed.username ||
      parsed.password ||
      (parsed.protocol !== 'https:' &&
        !(parsed.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(parsed.hostname)))
    ) {
      throw new Error('Public URLs must use HTTPS or local HTTP without credentials')
    }
  }
  return env
}
export type PublicEnv = ReturnType<typeof parsePublicEnv>
