import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Providers } from '../../app/Providers'
import { ApiError } from '../../api/client'
import { LiveAuthProvider, useLiveAuth } from './LiveAuth'

const mocks = vi.hoisted(() => ({
  getSession: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), subscribe: vi.fn(),
  get: vi.fn(),
}))
vi.mock('../../auth/supabase', () => ({
  supabase: { auth: {
    getSession: mocks.getSession, signInWithPassword: mocks.signIn,
    signOut: mocks.signOut, onAuthStateChange: mocks.subscribe,
  } },
}))
vi.mock('../../api/client', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../api/client')>(), apiGet: mocks.get,
}))

const session = {
  user: { id: 'user-one', user_metadata: { role: 'admin' } },
  access_token: 'synthetic-token', expires_at: Math.floor(Date.now() / 1000) + 3600,
}
let notify: (event: string, value: typeof session | null) => void
function Probe() {
  const { state, signIn, signOut, retry } = useLiveAuth()
  return <div>
    <p>{state.status === 'ready' ? 'ready ' + state.profile.role : state.status}</p>
    <button onClick={() => void signIn('test@example.com', 'synthetic-password')}>Sign in</button>
    <button onClick={() => void signOut()}>Sign out</button>
    <button onClick={retry}>Retry</button>
  </div>
}
function mount() {
  return render(<Providers><LiveAuthProvider><Probe /></LiveAuthProvider></Providers>)
}
beforeEach(() => {
  vi.resetAllMocks()
  mocks.subscribe.mockImplementation((callback) => {
    notify = callback
    return { data: { subscription: { unsubscribe: vi.fn() } } }
  })
  mocks.getSession.mockResolvedValue({ data: { session }, error: null })
  mocks.get.mockResolvedValue({ id: 'user-one', role: 'worker' })
  mocks.signOut.mockResolvedValue({ error: null })
})
afterEach(cleanup)

describe('live authentication with injected adapters', () => {
  it('restores the backend profile and ignores editable role metadata', async () => {
    mount()
    expect(await screen.findByText('ready worker')).toBeVisible()
    expect(mocks.get).toHaveBeenCalledWith('/me', expect.objectContaining({ token: 'synthetic-token' }))
  })
  it('rejects a mismatched profile and handles unauthorized responses', async () => {
    mocks.get.mockResolvedValueOnce({ id: 'another-user', role: 'admin' })
    mount()
    expect(await screen.findByText('denied')).toBeVisible()
    mocks.get.mockRejectedValueOnce(new ApiError(401, 'Request failed'))
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('expired')).toBeVisible()
  })
  it('recovers from an API outage without substituting demo data', async () => {
    mocks.get.mockRejectedValueOnce(new ApiError(0, 'Network request failed'))
    mount()
    expect(await screen.findByText('unavailable')).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('ready worker')).toBeVisible()
  })
  it('revalidates refreshed tokens and changes identity using the backend', async () => {
    mount()
    await screen.findByText('ready worker')
    mocks.get.mockResolvedValue({ id: 'user-two', role: 'expert' })
    act(() => notify('SIGNED_IN', { ...session, user: { ...session.user, id: 'user-two' }, access_token: 'new-synthetic-token' }))
    expect(await screen.findByText('ready expert')).toBeVisible()
    expect(mocks.get).toHaveBeenLastCalledWith('/me', expect.objectContaining({ token: 'new-synthetic-token' }))
  })
  it('signs out and blocks expired sessions', async () => {
    mount()
    await screen.findByText('ready worker')
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByText('signed-out')).toBeVisible()
    expect(mocks.signOut).toHaveBeenCalledWith({ scope: 'local' })
    act(() => notify('SIGNED_IN', { ...session, expires_at: 1 }))
    expect(await screen.findByText('expired')).toBeVisible()
  })
  it('keeps access blocked when sign-out fails', async () => {
    mocks.signOut.mockResolvedValue({ error: { message: 'synthetic failure' } })
    mount()
    await screen.findByText('ready worker')
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByText('signout-failed')).toBeVisible()
  })
  it('handles invalid credentials without requesting a profile', async () => {
    mocks.getSession.mockResolvedValue({ data: { session: null }, error: null })
    mocks.signIn.mockResolvedValue({ data: { session: null }, error: { status: 400 } })
    mount()
    await screen.findByText('signed-out')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(mocks.signIn).toHaveBeenCalled())
    expect(mocks.get).not.toHaveBeenCalled()
  })
})
