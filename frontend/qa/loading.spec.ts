import { test, expect } from '@playwright/test'

test('public and unauthorized routes do not load management workspaces', async ({ page }) => {
  const scripts: string[] = []
  page.on('request', (request) => {
    if (new URL(request.url()).pathname.endsWith('.js')) scripts.push(request.url())
  })
  await page.goto('/')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  expect(scripts.filter((url) => /\/(Administrator|Supervisor|Expert|WorkerJourney|SignIn)-/.test(url))).toEqual([])
  await page.goto('/demo')
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  expect(scripts.filter((url) => /\/(Administrator|Supervisor|Expert)-/.test(url))).toEqual([])
  await page.goto('/login')
  await page.getByLabel('Email address').fill('preview@example.com')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByLabel('Preview role').selectOption('worker')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  await page.goto('/manage/expert')
  await expect(page.getByRole('heading', { name: 'Permission denied' })).toBeVisible()
  expect(scripts.filter((url) => /\/(Administrator|Supervisor|Expert)-/.test(url))).toEqual([])
})

test('long localized input stays within the viewport', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.goto('/login')
  await page.getByLabel('Email address').fill('a'.repeat(120) + '@example.com')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
  await page.getByRole('button', { name: 'Resume task' }).click()
  await page.getByRole('link', { name: 'Type a note' }).click()
  const field = page.getByRole('textbox').first()
  await field.fill('अगला प्रमाण दर्ज करें। ଅଗାମୀ ପ୍ରମାଣ ଦାଖଲ କରନ୍ତୁ। ' + 'synthetic-identifier-'.repeat(20))
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})

test('failed deferred view offers a recovery path', async ({ page }) => {
  await page.route('**/assets/PublicRoutes-*.js', (route) => route.abort())
  await page.goto('/demo')
  await expect(page.getByRole('heading', { name: 'View unavailable' })).toBeVisible()
  await page.unroute('**/assets/PublicRoutes-*.js')
  await page.getByRole('button', { name: 'Reload page' }).click()
  await expect(page.getByRole('heading', { name: 'Your tasks' })).toBeVisible()
})

test('unknown public demo paths return to the landing page', async ({ page }) => {
  await page.goto('/demo/unknown')
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
})
