import { afterEach, expect, it, vi } from 'vitest'
import { apiGet, apiPost, ApiError } from './client'

vi.mock('../config/env', () => ({
  publicEnv: { VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1' },
}))
afterEach(() => {
  vi.unstubAllGlobals()
})
it('encodes path parameters and sends the bearer token only to the configured API', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify({ id: 'example' }), { status: 200 }))
  vi.stubGlobal('fetch', fetchMock)
  await apiGet('/sessions/{session_id}', {
    token: 'synthetic-token',
    params: { session_id: 'a/b' },
  })
  expect(fetchMock).toHaveBeenCalledWith(
    'http://127.0.0.1:8000/api/v1/sessions/a%2Fb',
    expect.objectContaining({
      headers: expect.objectContaining({ Authorization: 'Bearer synthetic-token' }),
    }),
  )
})
it('sends JSON with an idempotency key and sanitizes error messages', async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ code: 'conflict', message: 'sensitive detail' }), {
      status: 409,
    }),
  )
  vi.stubGlobal('fetch', fetchMock)
  const result = apiPost(
    '/sessions/{session_id}/text',
    { text: 'Synthetic note' },
    { token: 'synthetic-token', params: { session_id: 'example' }, idempotencyKey: 'example-key' },
  )
  await expect(result).rejects.toMatchObject({
    status: 409,
    code: 'conflict',
    message: 'Request failed',
  })
  expect(fetchMock).toHaveBeenCalledWith(
    expect.any(String),
    expect.objectContaining({
      method: 'POST',
      headers: expect.objectContaining({ 'Idempotency-Key': 'example-key' }),
    }),
  )
})
it('rejects missing parameters before making a request', async () => {
  const fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  await expect(
    apiGet('/sessions/{session_id}', { token: 'synthetic-token' }),
  ).rejects.toBeInstanceOf(ApiError)
  expect(fetchMock).not.toHaveBeenCalled()
})
