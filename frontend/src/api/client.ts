import { publicEnv } from '../config/env'
import type { paths } from './generated'

type Method = 'get' | 'post'
type PathFor<M extends Method> = {
  [P in keyof paths]: paths[P] extends Record<M, unknown> ? P : never
}[keyof paths]
type Operation<P extends keyof paths, M extends Method> = M extends keyof paths[P]
  ? NonNullable<paths[P][M]>
  : never
type JsonResponse<P extends keyof paths, M extends Method> =
  Operation<P, M> extends { responses: infer R }
    ? 200 extends keyof R
      ? R[200] extends { content: { 'application/json': infer V } }
        ? V
        : never
      : 201 extends keyof R
        ? R[201] extends { content: { 'application/json': infer V } }
          ? V
          : never
        : 202 extends keyof R
          ? R[202] extends { content: { 'application/json': infer V } } ? V : never
          : never
    : never
type JsonBody<P extends PathFor<'post'>> =
  Operation<P, 'post'> extends { requestBody: { content: { 'application/json': infer V } } }
    ? V
    : never

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
    public readonly code?: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}
type Options = {
  token: string
  params?: Record<string, string>
  signal?: AbortSignal
  timeoutMs?: number
  idempotencyKey?: string
}

async function request(
  path: string,
  method: Method,
  options: Options,
  body?: unknown,
  binary = false,
): Promise<unknown> {
  if (!publicEnv.VITE_API_BASE_URL) throw new ApiError(0, 'API is not configured')
  const resolved = path.replace(/\{([^}]+)\}/g, (_, key: string) => {
    const value = options.params?.[key]
    if (!value) throw new ApiError(0, 'Missing path parameter')
    return encodeURIComponent(value)
  })
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs ?? 10000)
  const cancel = () => controller.abort()
  if (options.signal?.aborted) cancel()
  options.signal?.addEventListener('abort', cancel, { once: true })
  const signal = controller.signal
  const headers: Record<string, string> = { Authorization: 'Bearer ' + options.token }
  const multipart = body instanceof FormData
  if (body !== undefined && !multipart) headers['Content-Type'] = 'application/json'
  if (options.idempotencyKey) headers['Idempotency-Key'] = options.idempotencyKey
  try {
    const response = await fetch(publicEnv.VITE_API_BASE_URL.replace(/\/$/, '') + resolved, {
      method: method.toUpperCase(),
      headers,
      signal,
      cache: 'no-store',
      body: body === undefined ? undefined : multipart ? body : JSON.stringify(body),
    })
    if (!response.ok) {
      let code: string | undefined
      try {
        const data: unknown = await response.json()
        if (typeof data === 'object' && data !== null && 'code' in data &&
            typeof data.code === 'string' && /^[a-zA-Z0-9_-]{1,64}$/.test(data.code)) code = data.code
      } catch { /* Non-JSON errors use the same safe message. */ }
      throw new ApiError(response.status, 'Request failed', code)
    }
    return await (binary ? response.blob() : response.json())
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw new ApiError(0, signal.aborted ? 'Request cancelled or timed out' : 'Network request failed')
  } finally {
    clearTimeout(timeout)
    options.signal?.removeEventListener('abort', cancel)
  }
}

// Explicit calls only. The Phase 9.2 screens use local fixtures.
export async function apiGet<P extends PathFor<'get'>>(
  path: P,
  options: Options,
): Promise<JsonResponse<P, 'get'>> {
  return (await request(path, 'get', options)) as JsonResponse<P, 'get'>
}
export async function apiPost<P extends PathFor<'post'>>(
  path: P,
  body: JsonBody<P>,
  options: Options,
): Promise<JsonResponse<P, 'post'>> {
  return (await request(path, 'post', options, body)) as JsonResponse<P, 'post'>
}

export async function apiAction<P extends PathFor<'post'>>(
  path: P, options: Options,
): Promise<JsonResponse<P, 'post'>> {
  return (await request(path, 'post', options)) as JsonResponse<P, 'post'>
}

export async function apiUpload(
  path: '/sessions/{session_id}/evidence', body: FormData, options: Options,
) {
  return request(path, 'post', options, body) as Promise<import('./generated').components['schemas']['Evidence']>
}

export async function apiDownload<P extends PathFor<'get'>>(path: P, options: Options): Promise<Blob> {
  return request(path, 'get', options, undefined, true) as Promise<Blob>
}
