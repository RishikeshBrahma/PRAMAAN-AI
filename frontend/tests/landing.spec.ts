import { test, expect } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

const screenshots = path.resolve('../docs/frontend/phase9_3_1_screenshots')

for (const width of [360, 390, 430, 768, 1440]) {
  test('landing layout and navigation at ' + width, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 768 ? 844 : 960 })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: /Every task guided/ })).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    if (width < 900) {
      const menu = page.getByRole('button', { name: 'Menu' })
      await menu.click()
      await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(menu).toHaveAttribute('aria-expanded', 'false')
      await menu.click()
    }
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Features' }).click()
    await expect(page).toHaveURL(/#features$/)
    await expect(page.getByRole('heading', { name: 'From field capture to review' })).toBeVisible()
    if (width === 390 || width === 1440) {
      await page.goto('/')
      await page.evaluate(() => document.fonts.ready)
      await mkdir(screenshots, { recursive: true })
      await page.screenshot({ path: path.join(screenshots, 'landing-' + width + '.png'), fullPage: true })
    }
    await page.addStyleTag({ content: 'html { font-size: 200%; }' })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
  })
}

test('public demo needs no sign-in and reset cannot unlock protected routes', async ({ page }) => {
  const externalRequests: string[] = []
  page.on('request', (request) => {
    if (!request.url().startsWith('http://127.0.0.1:5173/')) externalRequests.push(request.url())
  })
  await page.goto('/')
  await page.getByRole('link', { name: 'Explore interactive demo' }).click()
  await expect(page.getByRole('region', { name: 'Public demo controls' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  await page.getByRole('button', { name: 'Resume task' }).click()
  await page.getByRole('link', { name: 'Open recommended action' }).click()
  await page.getByRole('link', { name: 'Review 2.8 m' }).click()
  await page.getByRole('button', { name: 'Confirm value' }).click()
  await page.getByRole('link', { name: 'Open recommended action' }).click()
  await page.getByRole('button', { name: 'Load synthetic document' }).click()
  await page.getByLabel('I checked that the source is readable').check()
  await page.getByLabel('Observed value', { exact: true }).selectOption('Synthetic survey record')
  await page.getByRole('button', { name: 'Save for confirmation' }).click()
  await page.getByRole('button', { name: 'Confirm value' }).click()
  await page.getByRole('link', { name: 'Open recommended action' }).click()
  await page.getByRole('button', { name: 'Submit for review' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm' }).click()
  await expect(page.getByRole('heading', { name: 'Submission result' })).toBeVisible()
  await page.getByRole('button', { name: 'Reset demo' }).click()
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  await expect(page.getByText('3 of 5 confirmed')).toBeVisible()
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0)
  await page.getByLabel('Language').selectOption('hi')
  expect(await page.evaluate(() => localStorage.getItem('pramaan-language'))).toBeNull()
  await page.goto('/tasks')
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
  expect(externalRequests).toEqual([])
})

test('sign-in links and preview conflict lead to their respective routes', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.goto('/')
  await page.getByRole('link', { name: 'Review conflict' }).click()
  await expect(page.getByRole('heading', { name: 'Resolve conflict' })).toBeVisible()
  await page.getByRole('link', { name: 'Landing page' }).click()
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/login$/)
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible()
})

test('public reset preserves existing signed-in mock work', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email address').fill('worker@example.com')
  await page.getByLabel('Password').fill('demo-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('button', { name: 'Resume task' }).click()
  await page.getByRole('link', { name: 'Open recommended action' }).click()
  await page.getByRole('link', { name: 'Review 2.8 m' }).click()
  await page.getByRole('button', { name: 'Confirm value' }).click()
  await expect(page.getByText('4 of 5 confirmed')).toBeVisible()
  const before = await page.evaluate(() => sessionStorage.getItem('pramaan-demo-tasks-v1'))
  await page.goto('/demo')
  await expect(page.getByText('3 of 5 confirmed')).toBeVisible()
  await page.getByRole('button', { name: 'Reset demo' }).click()
  expect(await page.evaluate(() => sessionStorage.getItem('pramaan-demo-tasks-v1'))).toBe(before)
  await page.goto('/tasks')
  await expect(page.getByText('4 of 5 confirmed')).toBeVisible()
})
