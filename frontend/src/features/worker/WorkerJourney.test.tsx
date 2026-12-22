import { beforeEach, afterEach, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App } from '../../app/App'

beforeEach(() => { window.history.replaceState({}, '', '/login') })

afterEach(() => {
  cleanup()
  window.history.replaceState({}, '', '/')
  localStorage.clear()
})
it('shows worker guidance and blocks an incomplete dossier', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.type(await screen.findByLabelText('Email address'), 'worker@example.com')
  await user.type(screen.getByLabelText('Password'), 'demo-password')
  await user.click(await screen.findByRole('button', { name: 'Sign in' }))
  await screen.findByText('WO-1042 · Site A')
  await user.click(screen.getByRole('button', { name: 'Resume task' }))
  expect(await screen.findByRole('heading', { name: 'Guided task' })).toBeVisible()
  await user.click(screen.getByRole('link', { name: 'Preview dossier' }))
  expect(await screen.findByRole('button', { name: 'Submission blocked' })).toBeDisabled()
  expect(screen.getByText('Submission blocked', { selector: 'strong' })).toBeVisible()
}, 20000)
it('explains unavailable hardware and announces capture errors', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.type(await screen.findByLabelText('Email address'), 'worker@example.com')
  await user.type(screen.getByLabelText('Password'), 'demo-password')
  await user.click(await screen.findByRole('button', { name: 'Sign in' }))
  await user.click(await screen.findByRole('button', { name: 'Resume task' }))
  await user.click(await screen.findByRole('link', { name: 'Push to talk' }))
  expect(await screen.findByText('Microphone capture unavailable')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Save for confirmation' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Enter the value')
  await user.click(screen.getByRole('button', { name: 'Load synthetic transcript' }))
  expect(screen.getByLabelText('Synthetic transcript')).toHaveValue('Synthetic width is 2.80 metres.')
})
