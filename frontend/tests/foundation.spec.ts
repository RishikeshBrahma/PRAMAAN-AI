import { test, expect } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

const widths = [360, 390, 768, 1024, 1440]
const screenshots = path.resolve('./test-results/foundation-screenshots')

for (const width of widths) {
  test('mock screens at ' + width + 'px', async ({ page }) => {
    await mkdir(screenshots, { recursive: true })
    await page.setViewportSize({ width, height: width < 768 ? 844 : 960 })
    await page.goto('/login')
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width)
    await page.screenshot({
      path: path.join(screenshots, 'signin-' + width + '.png'),
      fullPage: true,
    })
    await page.keyboard.press('Tab')
    await expect(page.getByLabel('Language')).toBeFocused()
    await page.getByLabel('Email address').fill('worker@example.com')
    await page.getByLabel('Password').fill('demo-password')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
    await page.mouse.move(0, 0)
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width)
    await page.screenshot({
      path: path.join(screenshots, 'tasks-' + width + '.png'),
      fullPage: true,
    })
    await page.getByRole('tab', { name: 'Submitted' }).click()
    await expect(page.getByText('WO-1044 · Site C')).toBeVisible()
  })
}

test('showcase dialogs and operations navigation support keyboard', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 })
  await page.goto('/showcase')
  await page.getByRole('button', { name: 'Open dialog' }).click()
  await expect(page.getByRole('dialog', { name: 'Source details' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Open dialog' })).toBeFocused()
  await page.getByRole('link', { name: 'Expert shell' }).click()
  await expect(page.getByRole('heading', { name: 'Review workspace' })).toBeVisible()
  const columns = await page
    .locator('.review-grid')
    .evaluate((el) => getComputedStyle(el).gridTemplateColumns)
  expect(columns.split(' ')).toHaveLength(1)
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await expect(page.getByRole('dialog', { name: 'Navigation' })).toBeVisible()
  await page.keyboard.press('Escape')
})

test('worker screen reflows with enlarged text', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 844 })
  await page.goto('/login')
  await page.addStyleTag({ content: 'html { font-size: 200%; }' })
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(360)
  const target = await page.getByRole('button', { name: 'Sign in' }).boundingBox()
  expect(target?.height).toBeGreaterThanOrEqual(44)
})
