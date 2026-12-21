import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { App } from '../../app/App'

beforeEach(() => { window.history.replaceState({}, '', '/login') })

afterEach(() => {
  cleanup()
  window.history.replaceState({}, '', '/')
  localStorage.clear()
  vi.restoreAllMocks()
})
describe('mock worker journey', () => {
  it('validates fields and shows associated errors', async () => {
    const user = userEvent.setup()
    render(<App />)
    await user.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter a valid email address')).toBeVisible()
    expect(screen.getByLabelText('Email address')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('Use at least 8 characters')).toBeVisible()
  })
  it('opens local assignments, filters submissions and signs out without network calls', async () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    const user = userEvent.setup()
    render(<App />)
    await user.type(await screen.findByLabelText('Email address'), 'worker@example.com')
    await user.type(screen.getByLabelText('Password'), 'demo-password')
    await user.click(await screen.findByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Your tasks' })).toBeVisible()
    await user.click(screen.getByRole('tab', { name: 'Submitted' }))
    expect(await screen.findByText('WO-1044 · Site C')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'View submission' }))
    expect(await screen.findByRole('heading', { name: 'Task details' })).toBeVisible()
    await user.click(screen.getByRole('link', { name: 'Back to tasks' }))
    await user.click(await screen.findByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    expect(fetchSpy).not.toHaveBeenCalled()
  })
  it('guards task routes and stores only the language preference', async () => {
    window.history.replaceState({}, '', '/tasks')
    const user = userEvent.setup()
    render(<App />)
    await user.selectOptions(await screen.findByLabelText('Language'), 'hi')
    expect(localStorage.getItem('pramaan-language')).toBe('hi')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
  })
})
