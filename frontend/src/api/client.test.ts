import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiDownload, apiPost, apiUpload } from './client'

vi.mock('../config/env', () => ({ publicEnv: { VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1' } }))

afterEach(() => vi.unstubAllGlobals())

describe('authorized API transport', () => {
  it('sends multipart without overriding the browser boundary and accepts 202', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: 'evidence' }), { status: 202 }))
    vi.stubGlobal('fetch', fetchMock)
    const form = new FormData()
    form.append('modality', 'document')
    expect(await apiUpload('/sessions/{session_id}/evidence', form, {
      token: 'fixture', params: { session_id: 'session' }, idempotencyKey: 'request',
    })).toEqual({ id: 'evidence' })
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(url).toMatch(/\/sessions\/session\/evidence$/)
    expect(options.body).toBe(form)
    expect(options.headers).toEqual({ Authorization: 'Bearer fixture', 'Idempotency-Key': 'request' })
    expect(options.cache).toBe('no-store')
  })

  it('returns authorized binary content and hides server error messages', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('synthetic file'))
      .mockResolvedValueOnce(new Response(JSON.stringify({ code: 'forbidden', message: 'sensitive detail' }), { status: 403 }))
    vi.stubGlobal('fetch', fetchMock)
    const blob = await apiDownload('/reports/{report_id}/pdf', { token: 'fixture', params: { report_id: 'id' } })
    expect(blob.size).toBeGreaterThan(0)
    await expect(apiPost('/work-orders', { template_id: 'id', site: 'synthetic', priority: 'low' },
      { token: 'fixture' })).rejects.toMatchObject({ status: 403, code: 'forbidden', message: 'Request failed' })
  })

  it('rejects missing path parameters without sending a request', async () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    await expect(apiDownload('/reports/{report_id}/pdf', { token: 'fixture' })).rejects.toBeInstanceOf(ApiError)
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
