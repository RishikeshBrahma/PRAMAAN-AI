/* global window, document, MutationObserver, PerformanceObserver, performance, fetch, URL, process, setTimeout */
// Local production-preview measurements. No external services are contacted.
import { chromium } from '@playwright/test'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { gzipSync } from 'node:zlib'
import path from 'node:path'

const base = 'http://127.0.0.1:4174'
const server = spawn(process.execPath, ['node_modules/vite/bin/vite.js', 'preview',
  '--host', '127.0.0.1', '--port', '4174', '--strictPort'], { stdio: 'ignore' })
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
let browser
try {
  let ready = false
  for (let i = 0; i < 80; i++) {
    try { ready = (await fetch(base)).ok } catch { /* preview is starting */ }
    if (ready) break
    await sleep(250)
  }
  if (!ready) throw new Error('Production preview did not start')
  browser = await chromium.launch()
  const results = []
  for (const profile of ['local', 'slow-mobile']) {
    for (let run = 1; run <= 3; run++) {
      const context = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' })
      await context.route('**/*', (route) => new URL(route.request().url()).origin === base
        ? route.continue() : route.abort())
      const page = await context.newPage()
      const cdp = await context.newCDPSession(page)
      if (profile === 'slow-mobile') {
        await cdp.send('Network.enable')
        await cdp.send('Network.emulateNetworkConditions', {
          offline: false, latency: 150, downloadThroughput: 200 * 1024 / 8,
          uploadThroughput: 100 * 1024 / 8,
        })
        await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
      }
      await page.addInitScript(() => {
        window.__lab = { lcp: null, cls: 0, events: [] }
        for (const type of ['largest-contentful-paint', 'layout-shift', 'event']) {
          if (!PerformanceObserver.supportedEntryTypes.includes(type)) continue
          const observer = new PerformanceObserver((list) => {
            for (const entry of list.getEntries()) {
              if (type === 'largest-contentful-paint') window.__lab.lcp = entry.startTime
              if (type === 'layout-shift' && !entry.hadRecentInput) window.__lab.cls += entry.value
              if (type === 'event') window.__lab.events.push(entry.duration)
            }
          })
          observer.observe(type === 'event' ? { type, buffered: true, durationThreshold: 16 } : { type, buffered: true })
        }
      })
      await page.goto(base, { waitUntil: 'load' })
      await page.locator('h1').waitFor()
      await page.waitForTimeout(1000)
      const initial = await page.evaluate(() => {
        const nav = performance.getEntriesByType('navigation')[0]
        const resources = performance.getEntriesByType('resource')
        const js = resources.filter((entry) => new URL(entry.name).pathname.endsWith('.js'))
        const fonts = resources.filter((entry) => /[.]woff2?$/.test(new URL(entry.name).pathname))
        const css = resources.filter((entry) => new URL(entry.name).pathname.endsWith('.css'))
        return { loadMs: nav.loadEventEnd, domContentLoadedMs: nav.domContentLoadedEventEnd,
          lcpMs: window.__lab.lcp, cls: window.__lab.cls,
          jsTransferBytes: js.reduce((n, entry) => n + entry.transferSize, 0),
          jsEncodedBytes: js.reduce((n, entry) => n + entry.encodedBodySize, 0),
          resourceCount: resources.length,
          fontTransferBytes: fonts.reduce((n, entry) => n + entry.transferSize, 0),
          cssTransferBytes: css.reduce((n, entry) => n + entry.transferSize, 0),
          jsPaths: js.map((entry) => new URL(entry.name).pathname) }
      })
      await page.getByRole('button', { name: 'Menu' }).click()
      await page.waitForTimeout(300)
      const eventDurations = await page.evaluate(() => window.__lab.events)
      await page.evaluate(() => {
        window.__demoMs = null
        document.addEventListener('click', () => {
          const started = performance.now()
          const observer = new MutationObserver(() => {
            if ([...document.querySelectorAll('h1')].some((el) => el.textContent === 'Your tasks')) {
              window.__demoMs = performance.now() - started
              observer.disconnect()
            }
          })
          observer.observe(document.body, { childList: true, subtree: true, characterData: true })
        }, { capture: true, once: true })
      })
      await page.getByRole('navigation', { name: 'Main navigation' })
        .getByRole('link', { name: 'Explore demo', exact: true }).click()
      await page.getByRole('heading', { name: 'Your tasks' }).waitFor()
      await page.waitForFunction(() => window.__demoMs !== null)
      const demoNavigationMs = await page.evaluate(() => window.__demoMs)
      const gzipBytes = (await Promise.all(initial.jsPaths.map(async (file) =>
        gzipSync(await readFile(path.join('dist', file))).length))).reduce((a, b) => a + b, 0)
      results.push({ profile, run, ...initial, jsGzipBytes: gzipBytes,
        maxObservedEventMs: eventDurations.length ? Math.max(...eventDurations) : null, demoNavigationMs })
      await context.close()
    }
  }
  process.stdout.write(JSON.stringify(results, null, 2) + '\n')
} finally {
  await browser?.close()
  server.kill()
}
