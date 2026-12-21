import { test, expect, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import path from 'node:path'

const widths = [320, 360, 375, 390, 393, 412, 430, 480, 640, 768, 1024, 1280, 1440, 1920]
const id = (n: number) => '00000000-0000-4000-8000-' + String(n).padStart(12, '0')
type Role = 'worker' | 'supervisor' | 'expert' | 'admin'

async function signIn(page: Page, role: Role) {
  await page.goto('/login')
  await page.evaluate(() => sessionStorage.clear())
  await page.reload()
  await page.getByLabel('Email address').fill('preview@example.com')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByLabel('Preview role').selectOption(role)
  await page.getByRole('button', { name: 'Sign in' }).click()
  const heading: Record<Role, string> = {
    worker: 'Your tasks', supervisor: 'Operations overview', expert: 'Review queue', admin: 'Task templates',
  }
  await expect(page.getByRole('heading', { name: heading[role], level: 1 })).toBeVisible()
}

async function inspect(page: Page, route: string, width: number) {
  await page.goto(route)
  await expect(page.locator('h1').first()).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  const layout = await page.evaluate(() => {
    const root = document.documentElement
    const containers = [...document.querySelectorAll<HTMLElement>('.worker-content, .ops-main, .auth-shell, .landing')]
    const overflow = containers.filter((el) => el.scrollWidth > el.clientWidth + 1)
      .map((el) => ({ className: el.className, scroll: el.scrollWidth, client: el.clientWidth }))
    const controls = [...document.querySelectorAll<HTMLElement>('input:not([type=checkbox]), textarea, select')]
      .filter((el) => el.getClientRects().length && parseFloat(getComputedStyle(el).fontSize) < 16)
      .map((el) => el.outerHTML.slice(0, 100))
    const targets = [...document.querySelectorAll<HTMLElement>('button, a, input:not([type=checkbox]), select, textarea, summary')]
      .filter((el) => {
        const rect = el.getBoundingClientRect()
        const style = getComputedStyle(el)
        if (el.classList.contains('skip-link') && !el.matches(':focus')) return false
        return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden'
          && (rect.width < 43.5 || rect.height < 43.5)
      }).map((el) => [el.tagName, el.textContent?.trim().slice(0, 30),
        Math.round(el.getBoundingClientRect().width), Math.round(el.getBoundingClientRect().height)])
    return { width: root.scrollWidth, overflow, controls, targets }
  })
  expect(layout.width, route).toBeLessThanOrEqual(width)
  expect(layout.overflow, route).toEqual([])
  expect(layout.controls, route).toEqual([])
  expect(layout.targets, route).toEqual([])
  const shots: Record<string, string> = {
    '/': 'landing', '/login': 'login', '/demo': 'demo', '/tasks': 'assignments',
    ['/tasks/' + id(101) + '/work']: 'guided',
    ['/tasks/' + id(101) + '/review']: 'worker-dossier',
    ['/tasks/' + id(101) + '/conflict?field=width']: 'conflict',
    ['/tasks/' + id(101) + '/capture?kind=audio&field=length']: 'voice',
    ['/tasks/' + id(101) + '/capture?kind=image&field=width']: 'photo',
    ['/tasks/' + id(101) + '/capture?kind=document&field=document_reference']: 'document',
    '/manage/supervisor': 'supervisor', '/manage/expert': 'expert',
    '/manage/supervisor/orders/new': 'supervisor-create',
    '/manage/admin/providers': 'admin-providers',
    '/manage/expert/history': 'expert-history',
    ['/manage/expert/dossiers/' + id(501)]: 'expert-dossier', '/manage/admin': 'admin',
  }
  if (process.env.CAPTURE_RESPONSIVE === '1' && [390, 1440].includes(width)
      && test.info().project.name === 'chromium' && shots[route]) {
    const dir = path.resolve('../docs/frontend/phase9_4_1_screenshots')
    await mkdir(dir, { recursive: true })
    await page.screenshot({ path: path.join(dir, shots[route] + '-' + width + '.png'), fullPage: true })
  }
}

for (const width of widths) {
  test('production layouts at ' + width + 'px', async ({ page }) => {
    await page.setViewportSize({ width, height: 850 })
    const errors: string[] = []
    page.on('pageerror', (error) => errors.push(error.message))
    for (const route of ['/', '/login', '/demo', '/demo/tasks/' + id(101) + '/work']) await inspect(page, route, width)
    await signIn(page, 'worker')
    const worker = '/tasks/' + id(101)
    for (const route of ['/tasks', worker, ...['work', 'checklist', 'conflict?field=width',
      'capture?kind=audio&field=length', 'capture?kind=image&field=width', 'capture?kind=document&field=document_reference',
      'confirm?field=width', 'review', 'source'].map((view) => worker + '/' + view)]) {
      await inspect(page, route, width)
    }
    await inspect(page, '/tasks/' + id(102) + '/feedback', width)
    for (const [role, routes] of [
      ['supervisor', ['/manage/supervisor', '/manage/supervisor/orders', '/manage/supervisor/orders/new',
        '/manage/supervisor/orders/' + id(101), '/manage/supervisor/dossiers/' + id(501)]],
      ['expert', ['/manage/expert', '/manage/expert/dossiers', '/manage/expert/dossiers/' + id(501), '/manage/expert/history']],
      ['admin', ['/manage/admin', '/manage/admin/roles', '/manage/admin/providers', '/manage/admin/audit']],
    ] as const) {
      await signIn(page, role)
      for (const route of routes) await inspect(page, route, width)
      if (width < 1024) {
        await page.getByRole('button', { name: 'Open navigation' }).click()
        await expect(page.getByRole('dialog')).toBeVisible()
        if (process.env.CAPTURE_RESPONSIVE === '1' && width === 390 && test.info().project.name === 'chromium') {
          await page.screenshot({ path: path.resolve('../docs/frontend/phase9_4_1_screenshots', role + '-navigation-390.png') })
        }
        await page.keyboard.press('Escape')
        await expect(page.getByRole('dialog')).toHaveCount(0)
      }
    }
    expect(errors).toEqual([])
  })
}

test('landscape, enlarged text and reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const viewport of [{ width: 640, height: 360 }, { width: 1024, height: 768 }]) {
    await page.setViewportSize(viewport)
    await signIn(page, 'worker')
    await inspect(page, '/tasks/' + id(101) + '/work', viewport.width)
    await page.addStyleTag({ content: ':root { font-size: 200% !important }' })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width)
    await page.goto('/')
    await page.addStyleTag({ content: ':root { font-size: 200% !important }' })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width)
    await page.evaluate(() => sessionStorage.clear())
  }
})
