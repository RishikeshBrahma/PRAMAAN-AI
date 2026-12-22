import { describe, expect, it } from 'vitest'
import { parsePublicEnv } from './public-env'

describe('public configuration', () => {
  it('defaults to mock and strips unknown variables', () => {
    expect(parsePublicEnv({ DATABASE_URL: 'ignored' })).toEqual({ VITE_DATA_MODE: 'mock' })
  })
  it('rejects privileged keys and incomplete configuration', () => {
    const url = 'https://example.supabase.co'
    expect(() =>
      parsePublicEnv({ VITE_SUPABASE_URL: url, VITE_SUPABASE_ANON_KEY: 'sb_secret_example' }),
    ).toThrow()
    const service = 'x.' + btoa(JSON.stringify({ role: 'service_role' })) + '.x'
    expect(() =>
      parsePublicEnv({ VITE_SUPABASE_URL: url, VITE_SUPABASE_ANON_KEY: service }),
    ).toThrow()
    expect(() => parsePublicEnv({ VITE_SUPABASE_URL: url })).toThrow()
    expect(() => parsePublicEnv({ VITE_DATA_MODE: 'live' })).toThrow()
  })
  it('accepts public keys and rejects remote plaintext URLs', () => {
    expect(
      parsePublicEnv({
        VITE_SUPABASE_URL: 'https://example.supabase.co',
        VITE_SUPABASE_ANON_KEY: 'sb_publishable_example',
      }).VITE_DATA_MODE,
    ).toBe('mock')
    expect(() => parsePublicEnv({ VITE_API_BASE_URL: 'http://example.com' })).toThrow()
  })
  it('requires complete public configuration for explicit live mode', () => {
    const config = {
      VITE_DATA_MODE: 'live',
      VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1',
      VITE_SUPABASE_URL: 'https://example.supabase.co',
      VITE_SUPABASE_ANON_KEY: 'sb_publishable_example',
    }
    expect(parsePublicEnv(config).VITE_DATA_MODE).toBe('live')
    expect(() => parsePublicEnv({ ...config, VITE_API_BASE_URL: undefined })).toThrow()
    expect(() => parsePublicEnv({ ...config, VITE_SUPABASE_ANON_KEY: 'sb_secret_example' })).toThrow()
  })
})
