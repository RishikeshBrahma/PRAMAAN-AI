import { test, expect, type Page } from '@playwright/test'

test.beforeEach(async ({ context }) => {
  await context.route('**/*', r => ['127.0.0.1', 'localhost'].includes(new URL(r.request().url()).hostname)
    ? r.continue() : r.abort())
})

async function login(page: Page, role = 'worker') {
  await page.goto('/login')
  await page.getByLabel('Synthetic role').selectOption(role)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeVisible()
}
async function practice(page: Page) {
  await login(page)
  await page.getByRole('article').filter({ hasText: 'Synthetic capture practice' }).getByRole('link', { name: 'Task details' }).click()
  await page.getByRole('button', { name: /Start task|Open task/ }).click()
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
}

test('local roles, API session restoration and public demo isolation', async ({ page }) => {
  await practice(page)
  const url = page.url()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
  await page.goto('/demo')
  await expect(page.getByText('Public demo', { exact: false }).first()).toBeVisible()
  await page.goto(url)
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
  await page.goto('/manage/admin')
  await expect(page.getByRole('heading', { name: 'Permission denied' })).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.getByLabel('Synthetic role').selectOption('expert')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Review queue', exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Review dossier' }).first()).toBeVisible()
})

test('simulated microphone records valid WAV and discards without upload', async ({ page }) => {
  await practice(page)
  let uploads = 0
  page.on('request', r => { if (r.method() === 'POST' && r.url().endsWith('/evidence')) uploads++ })
  await page.getByLabel('Capture type').selectOption('audio')
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByText('Recording locally. Maximum 30 seconds.')).toBeVisible()
  await page.waitForTimeout(400) // A bounded synthetic sample; no physical microphone.
  await page.getByRole('button', { name: 'Stop recording' }).click()
  await expect(page.getByLabel('Recording playback')).toBeVisible()
  const header = await page.locator('audio').evaluate(async el => {
    const data = new DataView(await (await fetch((el as HTMLAudioElement).src)).arrayBuffer())
    return [data.getUint16(22, true), data.getUint32(24, true), data.getUint16(34, true), data.byteLength]
  })
  expect(header.slice(0, 3)).toEqual([1, 16000, 16])
  expect(header[3]).toBeGreaterThan(44)
  expect(header[3]).toBeLessThanOrEqual(960044)
  await page.getByRole('button', { name: 'Discard', exact: true }).click()
  await expect(page.locator('audio')).toHaveCount(0)
  expect(uploads).toBe(0)
})

test('simulated camera preview capture retake and permission recovery', async ({ page }) => {
  await practice(page)
  await page.getByRole('button', { name: 'Open camera' }).click()
  await expect(page.getByLabel('Camera preview')).toBeVisible()
  await expect.poll(() => page.locator('video').evaluate(el => (el as HTMLVideoElement).videoWidth)).toBeGreaterThan(0)
  await page.getByRole('button', { name: 'Capture photo', exact: true }).click()
  await expect(page.getByAltText('Selected evidence preview')).toBeVisible()
  await page.getByRole('button', { name: 'Retake photo' }).click()
  await expect(page.getByLabel('Camera preview')).toBeVisible()
  await page.getByRole('button', { name: 'Cancel capture' }).click()
  await page.evaluate(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('synthetic', 'NotAllowedError')) })
  await page.getByRole('button', { name: 'Open camera' }).click()
  await expect(page.getByRole('alert')).toContainText('permission denied or dismissed')
  await expect(page.getByLabel('Choose image file')).toBeEnabled()
})

test('cancel pending permission and no device preserve file fallback', async ({ page }) => {
  await practice(page)
  await page.evaluate(() => { navigator.mediaDevices.getUserMedia = () => new Promise(() => {}) })
  await page.getByLabel('Capture type').selectOption('audio')
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByRole('button', { name: 'Start microphone' })).toBeDisabled()
  await page.getByRole('button', { name: 'Cancel capture' }).click()
  await page.evaluate(() => { navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('synthetic', 'NotFoundError')) })
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByRole('alert')).toContainText('No suitable microphone')
})
