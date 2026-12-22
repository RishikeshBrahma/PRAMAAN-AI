/* global Buffer, URL, console, document, window, process */
// Invoked only by the guarded hosted verification harness. Credentials arrive on stdin.
import { chromium } from '@playwright/test'
import { stdin } from 'node:process'

let stage = 'initialization'
let browser
const contexts = []
const responses = []
const failures = []
try {
  const chunks = []
  for await (const chunk of stdin) chunks.push(chunk)
  const config = JSON.parse(Buffer.concat(chunks).toString('utf8'))
  browser = await chromium.launch()
  async function login(role, width, height) {
    const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' })
    contexts.push(context)
    await context.route('**/*', async route => {
      const request = route.request()
      const url = new URL(request.url())
      const origin = url.origin
      if (config.fixture && origin === config.supabase) {
        const headers = { 'access-control-allow-origin': config.frontend,
          'access-control-allow-headers': '*', 'access-control-allow-methods': 'GET,POST,OPTIONS' }
        if (request.method() === 'OPTIONS' || url.pathname.endsWith('/logout'))
          return route.fulfill({ status: 200, headers, json: {} })
        if (url.pathname.endsWith('/token')) {
          const body = request.postDataJSON()
          const user = Object.values(config.users).find(u => u.email === body.email || u.refresh_token === body.refresh_token)
          if (!user) return route.fulfill({ status: 400, headers, json: { error: 'invalid_grant' } })
          return route.fulfill({ status: 200, headers, json: {
            access_token: user.token, refresh_token: user.refresh_token, token_type: 'bearer',
            expires_in: 3600, expires_at: Math.floor(Date.now() / 1000) + 3600,
            user: { id: user.id, email: user.email, aud: 'authenticated', role: 'authenticated' },
          } })
        }
        return route.fulfill({ status: 404, headers, json: {} })
      }
      return [config.frontend, config.api, config.supabase].includes(origin) ? route.continue() : route.abort()
    })
    const page = await context.newPage()
    page.on('response', response => {
      const url = new URL(response.url())
      if (url.origin === config.api) {
        const path = url.pathname.replace(/[0-9a-f]{8}-[0-9a-f-]{27,}/gi, ':id')
        responses.push(response.status() + ' ' + path)
        if (responses.length > 15) responses.shift()
      }
    })
    page.on('requestfailed', request => {
      const url = new URL(request.url())
      if (url.origin === config.api) failures.push(url.pathname.replace(/[0-9a-f]{8}-[0-9a-f-]{27,}/gi, ':id'))
    })
    page.on('pageerror', error => failures.push('Browser error: ' + error.name))
    context.page = page
    page.setDefaultTimeout(120000)
    stage = role + ' sign-in'
    await page.goto(config.frontend + '/login')
    await page.getByLabel('Email address').fill(config.users[role].email)
    await page.getByLabel('Password').fill(config.users[role].password)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await page.getByRole('button', { name: 'Sign out' }).waitFor()
    const heading = { supervisor: 'Work orders', worker: 'Your tasks', expert: 'Review queue', admin: 'Task templates' }[role]
    await page.getByRole('heading', { name: heading }).waitFor()
    console.log(stage + ' PASS')
    return page
  }
  const supervisor = await login('supervisor', 1440, 960)
  stage = 'select template'
  await supervisor.getByLabel('Task template').selectOption({ label: config.template })
  await supervisor.getByLabel('Site', { exact: true }).fill(config.site)
  stage = 'create order'
  await supervisor.getByRole('button', { name: 'Create order' }).click()
  const order = supervisor.locator('article').filter({ has: supervisor.getByRole('heading', { name: config.site }) })
  stage = 'assign worker'
  await order.getByLabel('Authorized worker UUID').fill(config.users.worker.id)
  await order.getByRole('button', { name: 'Assign worker' }).click()
  await order.getByText('Worker · ' + config.users.worker.id).waitFor()
  stage = 'assign reviewer'
  await order.getByLabel('Authorized expert UUID').fill(config.users.expert.id)
  await order.getByRole('button', { name: 'Assign reviewer' }).click()
  await order.getByText('Reviewer · ' + config.users.expert.id).waitFor()
  await supervisor.evaluate(() => window.scrollTo(0, 0))
  if (config.screenshots) await supervisor.screenshot({ path: config.screenshots + '/' + (config.fixture ? 'local-' : '') + 'supervisor-1440.png',
    mask: config.fixture ? [] : [supervisor.locator('article p'), supervisor.getByLabel('Authorized worker UUID'), supervisor.getByLabel('Authorized expert UUID')] })
  console.log(stage + ' PASS')

  const worker = await login('worker', 390, 844)
  stage = 'worker start and evidence'
  const card = worker.locator('article').filter({ hasText: config.site })
  await card.getByRole('link', { name: 'Task details' }).click()
  stage = 'start worker task'
  await worker.getByRole('button', { name: 'Start task' }).click()
  stage = 'load worker session'
  await worker.getByRole('heading', { name: 'Guided task' }).waitFor()
  const sessionId = new URL(worker.url()).pathname.split('/').at(-1)
  if (config.fixture) {
    stage = 'validate and upload synthetic PDF'
    await worker.getByLabel('Evidence file').setInputFiles({ name: 'invalid.pdf', mimeType: 'application/pdf', buffer: Buffer.from('invalid') })
    await worker.getByRole('button', { name: 'Upload file' }).click()
    await worker.getByText('The input was rejected by the task policy.', { exact: false }).waitFor()
    await worker.getByLabel('Evidence file').setInputFiles({ name: 'synthetic.pdf', mimeType: 'application/pdf', buffer: Buffer.from(config.pdf, 'base64') })
    await worker.getByRole('button', { name: 'Upload file' }).click()
    await worker.getByRole('button', { name: 'Download original' }).first().waitFor()
    console.log(stage + ' PASS')
  }
  stage = 'save typed evidence'
  await worker.getByLabel('Typed evidence').fill('Synthetic sample finding')
  await worker.getByRole('button', { name: 'Save note' }).click()
  stage = 'record observation'
  const textSource = await worker.getByLabel('Source', { exact: true }).locator('option').filter({ hasText: 'text ·' }).getAttribute('value')
  if (!textSource) throw new Error('Missing text source')
  await worker.getByLabel('Source', { exact: true }).selectOption(textSource)
  await worker.getByLabel('Observed value').fill('Synthetic sample finding')
  await worker.getByRole('button', { name: 'Record observation' }).click()
  stage = 'confirm observation'
  await worker.getByRole('button', { name: 'Confirm value' }).click()
  await worker.getByRole('button', { name: 'Submit for expert review' }).waitFor()
  console.log(stage + ' PASS')
  stage = 'responsive layout'
  for (const width of [320, 360, 375, 390, 393, 412, 430, 480, 640, 768, 1024, 1280, 1440, 1920]) {
    await worker.setViewportSize({ width, height: 844 })
    const overflow = await worker.evaluate(() => {
      const content = document.querySelector('.worker-content')
      return { page: document.documentElement.scrollWidth, content: content?.scrollWidth, available: content?.clientWidth,
        elements: [...(content?.querySelectorAll('*') ?? [])].filter(el => el.getBoundingClientRect().right > window.innerWidth + 1)
          .slice(0, 5).map(el => el.tagName + '.' + String(el.className).slice(0, 60)) }
    })
    if (overflow.page > width || overflow.content > overflow.available) {
      console.log('Layout overflow at ' + width + ': ' + JSON.stringify(overflow))
      throw new Error('overflow')
    }
  }
  await worker.setViewportSize({ width: 390, height: 844 })
  await worker.locator('.worker-content').evaluate(el => { el.scrollTop = 0 })
  if (config.screenshots) await worker.screenshot({ path: config.screenshots + '/' + (config.fixture ? 'local-' : '') + 'worker-390.png' })
  await worker.reload()
  await worker.getByRole('button', { name: 'Submit for expert review' }).waitFor()
  console.log(stage + ' PASS')
  stage = 'submit first version'
  await worker.getByRole('button', { name: 'Submit for expert review' }).click()
  await worker.getByText('Awaiting review', { exact: false }).first().waitFor()
  console.log(stage + ' PASS')

  const expert = await login('expert', 768, 960)
  stage = 'expert requests rework'
  await expert.getByRole('link', { name: 'Review dossier' }).first().click()
  await expert.getByLabel('Outcome').selectOption('rework_requested')
  await expert.getByLabel('Review remarks').fill('Synthetic rework request')
  if (config.screenshots) await expert.screenshot({ path: config.screenshots + '/' + (config.fixture ? 'local-' : '') + 'expert-768.png' })
  await expert.getByRole('button', { name: 'Save review' }).click()
  await expert.getByText(/Review recorded\.|Review outcome · rework_requested/).first().waitFor()
  console.log(stage + ' PASS')
  stage = 'worker rework and resubmission'
  await worker.reload()
  await worker.getByRole('button', { name: 'Correct value' }).click()
  await worker.getByLabel('Corrected value').fill('Synthetic corrected finding')
  await worker.getByLabel('Correction reason').fill('Synthetic review correction')
  await worker.getByRole('button', { name: 'Save correction' }).click()
  await worker.getByRole('button', { name: 'Submit for expert review' }).waitFor()
  await worker.getByRole('button', { name: 'Submit for expert review' }).click()
  await worker.getByText('Version 2', { exact: false }).waitFor()
  console.log(stage + ' PASS')
  stage = 'expert reviews updated version'
  await expert.goto(config.frontend + '/manage/expert')
  await expert.getByRole('link', { name: 'Review dossier' }).first().click()
  await expert.getByLabel('Outcome').selectOption('reviewed')
  await expert.getByLabel('Review remarks').fill('Synthetic review complete')
  await expert.getByRole('button', { name: 'Save review' }).click()
  const reportId = new URL(expert.url()).pathname.split('/').at(-1)
  await expert.getByText(/Review recorded\.|Review outcome · reviewed/).first().waitFor()
  console.log(stage + ' PASS')
  stage = 'supervisor observes status'
  await supervisor.reload()
  await supervisor.getByLabel('Session UUID').fill(sessionId)
  await supervisor.getByRole('button', { name: 'Load session' }).click()
  await supervisor.getByText('Status · reviewed', { exact: true }).waitFor()
  console.log(stage + ' PASS')
  stage = 'administrator read-only diagnostics'
  const admin = await login('admin', 1440, 960)
  await admin.getByRole('link', { name: 'Provider health' }).click()
  await admin.getByRole('heading', { name: 'Provider health' }).waitFor()
  await admin.getByRole('link', { name: 'Audit records' }).click()
  await admin.getByLabel('Dossier UUID').fill(reportId)
  await admin.getByRole('button', { name: 'Load audit' }).click()
  await admin.locator('pre').waitFor()
  console.log(stage + ' PASS')
  stage = 'worker route restriction'
  await worker.goto(config.frontend + '/manage/admin')
  await worker.getByRole('heading', { name: 'Permission denied' }).waitFor()
  console.log(stage + ' PASS')
} catch {
  console.log('FAILED at ' + stage)
  console.log('Recent API responses: ' + responses.join(', '))
  console.log('Request failures: ' + failures.join(', '))
  process.exitCode = 1
} finally {
  for (const context of contexts) {
    try {
      const button = context.page?.getByRole('button', { name: 'Sign out' })
      if (button && await button.count()) {
        await button.first().click({ timeout: 10000 })
        await context.page.getByRole('button', { name: 'Sign in', exact: true }).waitFor({ timeout: 30000 })
      }
    } catch { console.log('Browser sign-out could not be confirmed') }
    await context.close()
  }
  await browser?.close()
}
