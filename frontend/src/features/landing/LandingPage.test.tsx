import { afterEach, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { LandingPage } from './LandingPage'

afterEach(cleanup)

it('links visitors to the demo and existing sign-in', () => {
  render(<MemoryRouter><LandingPage /></MemoryRouter>)
  expect(screen.getByRole('heading', { name: /Every task guided/ })).toBeVisible()
  expect(screen.getByRole('link', { name: 'Explore interactive demo' })).toHaveAttribute('href', '/demo')
  expect(screen.getAllByRole('link', { name: 'Sign in' })[0]).toHaveAttribute('href', '/login')
  expect(screen.getByRole('heading', { name: 'People remain in control.' })).toBeVisible()
})

it('closes the navigation disclosure with Escape', async () => {
  const user = userEvent.setup()
  render(<MemoryRouter><LandingPage /></MemoryRouter>)
  const toggle = screen.getByRole('button', { name: 'Menu' })
  await user.click(toggle)
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  await user.keyboard('{Escape}')
  expect(toggle).toHaveAttribute('aria-expanded', 'false')
})
