import { test, expect } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).hostname === '127.0.0.1'
    ? route.continue() : route.abort())
})

test('competition worker guidance and synthetic speech preview', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/login')
  await page.getByLabel('Email address').fill('worker@example.test')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Resume task' }).click()
  await expect(page.getByRole('heading', { name: 'Guided task' })).toBeVisible()
  const dir = path.resolve(process.env.PLAYWRIGHT_SCREENSHOT_DIR || '../docs/phase9_7/screenshots')
  await mkdir(dir, { recursive: true })
  await page.screenshot({ path: path.join(dir, 'worker-guidance-390.png'), fullPage: true })
  await page.getByRole('link', { name: 'Push to talk' }).click()
  await page.getByRole('button', { name: 'Load synthetic transcript' }).click()
  await page.screenshot({ path: path.join(dir, 'worker-speech-390.png'), fullPage: true })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
