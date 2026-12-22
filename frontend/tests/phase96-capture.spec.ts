import { test, expect } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

test('local capture controls validate and recover at 320px', async ({ page }) => {
  await page.goto('/tests/capture-harness.html')
  await expect(page.getByLabel('Capture type')).toBeVisible()
  await page.getByLabel('Capture type').selectOption('document')
  await page.getByLabel('Choose document file').setInputFiles({
    name: 'sample.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 synthetic'),
  })
  await expect(page.getByText('Preview PDF')).toBeVisible()
  await page.getByRole('button', { name: 'Discard' }).click()
  await page.getByLabel('Capture type').selectOption('audio')
  await page.getByRole('button', { name: 'Start microphone' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  const dir = path.resolve('../docs/phase9_6/screenshots')
  await mkdir(dir, { recursive: true })
  await page.screenshot({ path: path.join(dir, 'capture-denied-320.png'), fullPage: true })
})
