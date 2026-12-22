import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { LiveRoutes } from './LiveRoutes'

const mocks = vi.hoisted(() => ({
  getSession: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), get: vi.fn(),
}))
vi.mock('../auth/supabase', () => ({
  supabase: { auth: {
    getSession: mocks.getSession, signInWithPassword: mocks.signIn, signOut: mocks.signOut,
    onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => {} } } }),
  } },
}))
vi.mock('../api/client', async (importOriginal) => ({
  ...await importOriginal<typeof import('../api/client')>(), apiGet: mocks.get,
}))
beforeEach(() => {
  vi.resetAllMocks()
  mocks.getSession.mockResolvedValue({ data: { session: null }, error: null })
})
afterEach(cleanup)
function open(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><LiveRoutes /></MemoryRouter>)
}
it('shows a safe sign-in error without a role selector', async () => {
  mocks.signIn.mockResolvedValue({ data: { session: null }, error: { status: 400 } })
  const user = userEvent.setup()
  open('/login')
  await user.type(await screen.findByLabelText('Email address'), 'test@example.com')
  await user.type(screen.getByLabelText('Password'), 'synthetic-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Email or password is incorrect')
  expect(screen.queryByLabelText(/role/i)).not.toBeInTheDocument()
  expect(mocks.get).not.toHaveBeenCalled()
})
it('denies navigation outside the backend profile role', async () => {
  mocks.getSession.mockResolvedValue({ data: { session: {
    user: { id: 'synthetic-user', user_metadata: { role: 'admin' } },
    access_token: 'synthetic-token', expires_at: Math.floor(Date.now() / 1000) + 3600,
  } }, error: null })
  mocks.get.mockResolvedValue({ id: 'synthetic-user', role: 'worker' })
  open('/manage/admin')
  expect(await screen.findByRole('heading', { name: 'Permission denied' })).toBeVisible()
})
