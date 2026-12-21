/* global process, setTimeout, fetch, chrome, window, document, console */
// Exercise Chromium's native per-site zoom with a temporary local extension.
import { chromium } from '@playwright/test'
import { spawn } from 'node:child_process'
import { mkdtemp, mkdir, writeFile, rm } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'

const temporary = await mkdtemp(path.join(os.tmpdir(), 'pramaan-zoom-'))
const extension = path.join(temporary, 'extension')
const base = 'http://127.0.0.1:4176'
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', 'preview',
  '--host', '127.0.0.1', '--port', '4176', '--strictPort'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
let context
try {
  await mkdir(extension)
  await writeFile(path.join(extension, 'manifest.json'), JSON.stringify({
    manifest_version: 3, name: 'Local zoom verification', version: '1.0',
    permissions: ['tabs'], host_permissions: ['http://127.0.0.1/*'],
    background: { service_worker: 'background.js' },
  }))
  await writeFile(path.join(extension, 'background.js'), 'chrome.runtime.onInstalled.addListener(() => {})')
  let ready = false
  for (let i = 0; i < 80; i++) {
    try { ready = (await fetch(base)).ok } catch { /* preview is starting */ }
    if (ready) break
    await sleep(250)
  }
  if (!ready) throw new Error('Production preview did not start')
  context = await chromium.launchPersistentContext(path.join(temporary, 'profile'), {
    channel: 'chromium', headless: true, viewport: null,
    args: ['--window-size=1280,900', '--disable-extensions-except=' + extension, '--load-extension=' + extension],
  })
  const worker = context.serviceWorkers()[0] ?? await context.waitForEvent('serviceworker')
  const page = context.pages()[0] ?? await context.newPage()
  await page.goto(base)
  const before = await page.evaluate(() => ({ width: window.innerWidth, dpr: window.devicePixelRatio }))
  await worker.evaluate(async (origin) => {
    const tab = (await chrome.tabs.query({})).find((item) => item.url?.startsWith(origin))
    if (!tab?.id) throw new Error('Preview tab not found')
    await chrome.tabs.setZoom(tab.id, 2)
  }, base)
  await page.waitForFunction((dpr) => window.devicePixelRatio >= dpr * 1.8, before.dpr)
  const after = await page.evaluate(() => ({ width: window.innerWidth, dpr: window.devicePixelRatio }))
  const check = async (route) => {
    await page.goto(base + route)
    await page.locator('h1').first().waitFor()
    const size = await page.evaluate(() => ({ viewport: window.innerWidth, content: document.documentElement.scrollWidth }))
    if (size.content > size.viewport + 1) throw new Error('Horizontal overflow at ' + route)
    return { route, ...size }
  }
  const screens = [await check('/'), await check('/login'), await check('/demo')]
  await page.goto(base + '/login')
  await page.getByLabel('Email address').fill('preview@example.com')
  await page.getByLabel('Password').fill('synthetic-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.getByRole('heading', { name: 'Your tasks' }).waitFor()
  screens.push(await check('/tasks'))
  await page.getByRole('button', { name: 'Resume task' }).click()
  await page.getByRole('heading', { name: 'Guided task' }).waitFor()
  screens.push(await check('/tasks/00000000-0000-4000-8000-000000000101/work'))
  for (const [role, heading] of [['supervisor', 'Operations overview'], ['expert', 'Review queue'], ['admin', 'Task templates']]) {
    await page.evaluate(() => window.sessionStorage.clear())
    await page.goto(base + '/login')
    await page.getByLabel('Email address').fill('preview@example.com')
    await page.getByLabel('Password').fill('synthetic-password')
    await page.getByLabel('Preview role').selectOption(role)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await page.getByRole('heading', { name: heading }).waitFor()
    screens.push(await check('/manage/' + role))
    await page.getByRole('button', { name: 'Open navigation' }).click()
    await page.getByRole('dialog').waitFor()
    await page.keyboard.press('Escape')
  }
  console.log(JSON.stringify({ before, after, screens }, null, 2))
} finally {
  await context?.close()
  server.kill()
  if (path.dirname(temporary) === os.tmpdir() && path.basename(temporary).startsWith('pramaan-zoom-')) {
    await rm(temporary, { recursive: true, force: true, maxRetries: 3 })
  }
}
