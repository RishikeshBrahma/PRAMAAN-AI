import { test, expect, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort())
})

const userId = '00000000-0000-4000-8000-000000000001'
const evidenceId = '00000000-0000-4000-8000-000000000002'
const sessionId = '00000000-0000-4000-8000-000000000003'
const orderId = '00000000-0000-4000-8000-000000000004'
const observationId = '00000000-0000-4000-8000-000000000005'
const profile = { id: userId, role: 'worker', display_name: 'Synthetic worker' }
const user = { id: userId, aud: 'authenticated', role: 'authenticated', email: 'worker@example.test',
  app_metadata: {}, user_metadata: {}, created_at: '2026-01-01T00:00:00Z' }
const token = [Buffer.from('{"alg":"HS256","typ":"JWT"}').toString('base64url'),
  Buffer.from(JSON.stringify({ sub: userId, exp: Math.floor(Date.now()/1000)+3600, role: 'authenticated' })).toString('base64url'), 'synthetic'].join('.')

async function setup(page: Page) {
  const state = { expired: false, interrupt: false, keys: [] as string[], uploaded: false, decisions: [] as string[], uploads: [] as string[] }
  await page.route('**/*', async route => {
    const req = route.request()
    const url = new URL(req.url())
    if (url.hostname !== '127.0.0.1') { await route.abort(); return }
    const p = url.pathname
    const send = (data: unknown, status = 200) => route.fulfill({ status, json: data })
    if (p.startsWith('/auth/v1/')) {
      if (p.endsWith('/token')) return send({ access_token: token, refresh_token: 'synthetic-refresh',
        token_type: 'bearer', expires_in: 3600, user })
      if (p.endsWith('/logout')) return send({})
      return send(user)
    }
    if (!p.startsWith('/api/v1/')) return route.continue()
    if (state.expired) return send({ code: 'expired' }, 401)
    if (p.endsWith('/me')) return send(profile)
    if (p.endsWith('/evidence') && req.method() === 'POST') {
      state.keys.push(req.headers()['idempotency-key'] ?? '')
      state.uploads.push('upload')
      if (state.interrupt) { state.interrupt = false; await route.abort('failed'); return }
      state.uploaded = true
      return send({ id: evidenceId, modality: 'document' })
    }
    if (p.endsWith('/confirmations')) {
      state.decisions.push(req.postDataJSON().decision)
      return send({ id: observationId })
    }
    if (p.endsWith('/preview')) return send({
      template: { id: 'template' }, snapshot: { canonical: {} }, complete: false, unresolved: ['Missing width'],
      evidence: state.uploaded ? [{ id: evidenceId, modality: 'document', quality_status: 'unknown' }] : [],
      observations: [{ id: observationId, field_key: 'width', raw_value: 12, normalized_value: 12,
        unit: 'm', status: 'unconfirmed', revision: 1, sources: [{ evidence_id: evidenceId }] }],
    })
    if (p.endsWith('/templates')) return send([{ id: 'template', fields: [{ key: 'width', kind: 'number' }] }])
    if (p.endsWith('/reports')) return send([])
    if (p.endsWith('/sessions/' + sessionId)) return send({ id: sessionId, order_id: orderId,
      status: 'in_progress', revision: 1, completed: 0, required: 1 })
    if (p.endsWith('/work-orders/my')) return send([])
    return send({})
  })
  await page.goto('/login')
  await page.getByLabel('Email address').fill('worker@example.test')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Worker workspace')).toBeVisible()
  await page.goto('/tasks/' + orderId + '/' + sessionId)
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
  return state
}

test('microphone recording and playback at mobile widths', async ({ page }) => {
  await setup(page)
  for (const width of [320, 390, 430]) {
    await page.setViewportSize({ width, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (process.env.PLAYWRIGHT_SCREENSHOT_DIR) {
      await mkdir(process.env.PLAYWRIGHT_SCREENSHOT_DIR, { recursive: true })
      await page.screenshot({ path: path.join(process.env.PLAYWRIGHT_SCREENSHOT_DIR, 'worker-' + width + '.png'), fullPage: true })
    }
  }
  await page.getByLabel('Capture type').selectOption('audio')
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByRole('button', { name: 'Stop recording' })).toBeEnabled()
  await page.waitForTimeout(500)
  await page.getByRole('button', { name: 'Stop recording' }).click()
  await expect(page.locator('audio')).toBeVisible()
  await page.locator('audio').evaluate(async audio => { await (audio as HTMLAudioElement).play() })
  await page.getByRole('button', { name: 'Discard' }).click()
  await expect(page.locator('audio')).toHaveCount(0)
  const dir = path.resolve(process.env.PLAYWRIGHT_SCREENSHOT_DIR || '../docs/phase9_6_1/screenshots')
  await mkdir(dir, { recursive: true })
  await page.getByLabel('Capture type').selectOption('document')
  await page.screenshot({ path: path.join(dir, 'worker-capture-430.png'), fullPage: true })
})

test('upload retry, confirmation, correction and expiry', async ({ page }) => {
  const state = await setup(page)
  await page.getByLabel('Take photo').setInputFiles({ name: 'synthetic.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aXioAAAAASUVORK5CYII=', 'base64') })
  await expect(page.getByAltText('Selected evidence preview')).toBeVisible()
  await page.getByRole('button', { name: 'Discard' }).click()
  await page.getByLabel('Capture type').selectOption('document')
  await page.getByLabel('Choose document file').setInputFiles({ name: 'synthetic.pdf',
    mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 synthetic') })
  await expect(page.getByText('Preview PDF')).toBeVisible()
  state.interrupt = true
  await page.getByRole('button', { name: 'Upload file' }).click()
  await expect(page.getByText(/request could not be confirmed/)).toBeVisible()
  await page.getByRole('button', { name: 'Upload file' }).click()
  await expect.poll(() => state.keys.length).toBe(2)
  expect(state.keys[0]).toBe(state.keys[1])
  await page.getByRole('button', { name: 'Confirm value' }).click()
  await page.getByRole('button', { name: 'Correct value' }).click()
  await page.getByLabel('Corrected value').fill('13')
  await page.getByLabel('Correction reason').fill('Synthetic correction')
  await page.getByRole('button', { name: 'Save correction' }).click()
  await expect.poll(() => state.decisions).toEqual(['confirm', 'correct'])
  state.expired = true
  await page.reload()
  await expect(page.getByText(/session has expired/)).toBeVisible()
  state.expired = false
  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await page.getByLabel('Email address').fill('worker@example.test')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Worker workspace')).toBeVisible()
  await page.goto('/tasks/' + orderId + '/' + sessionId)
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
  await expect(page.getByText('Missing width')).toBeVisible()
})

test('camera file upload uses an idempotency key', async ({ page }) => {
  const state = await setup(page)
  await page.getByLabel('Take photo').setInputFiles({ name: 'synthetic.png', mimeType: 'image/png',
    buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aXioAAAAASUVORK5CYII=', 'base64') })
  await page.getByRole('button', { name: 'Upload file' }).click()
  await expect.poll(() => state.keys.length).toBe(1)
  expect(state.keys[0]).toMatch(/^[0-9a-f-]{36}$/)
})

test('denied microphone permission offers a file fallback', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => { throw new DOMException('Denied', 'NotAllowedError') }
  })
  await setup(page)
  await page.getByLabel('Capture type').selectOption('audio')
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByRole('alert')).toContainText('Microphone access was denied')
  await expect(page.getByLabel('Choose audio file')).toBeVisible()
})

test('public demo stays isolated from authenticated API', async ({ page }) => {
  let calls = 0
  await page.route('**/api/v1/**', async route => { calls++; await route.abort() })
  await page.goto('/demo/tasks')
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  expect(calls).toBe(0)
})
