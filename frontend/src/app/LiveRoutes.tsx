import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { lazy, Suspense, useState } from 'react'
import { LiveAuthProvider, useLiveAuth } from '../features/auth/LiveAuth'
import { AuthLayout, PageHeading } from '../layouts/Layouts'
import { publicEnv } from '../config/env'
import { Button, Select, TextInput } from '../components/controls'
import { ErrorState } from '../components/feedback'
import { Providers } from './Providers'
import type { Profile } from '../api/types'
import { RouteLoading } from './RouteLoading'

const LiveWorkspace = lazy(() => import('../features/live/LiveWorkspace').then(m => ({ default: m.LiveWorkspace })))

function home(role: Profile['role']) {
  return role === 'worker' ? '/tasks' : '/manage/' + role
}

function LiveSignIn() {
  const { signIn } = useLiveAuth()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  return <form className="auth-form" onSubmit={async (event) => {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError(null)
    const message = await signIn(String(form.get(publicEnv.VITE_DATA_MODE === 'local' ? 'role' : 'email') ?? '').trim(), String(form.get('password') ?? ''))
    setError(message)
    setBusy(false)
  }}>
    <AuthLayout actions={<Button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>}>
      <PageHeading context="Workspace access" title="Sign in" description="Access your authorized field workspace." />
      {publicEnv.VITE_DATA_MODE === 'local' ? <>
        <p role="status">Local backend-connected · synthetic identities · mock AI. Memory resets when the API stops. No hosted services.</p>
        <Select label="Synthetic role" name="role"><option value="worker">Worker</option><option value="supervisor">Supervisor</option><option value="expert">Expert</option><option value="admin">Administrator</option></Select>
      </> : <><TextInput label="Email address" name="email" type="email" autoComplete="username" required />
      <TextInput label="Password" name="password" type="password" autoComplete="current-password" required /></>}
      {error && <ErrorState message={error} />}
    </AuthLayout>
  </form>
}

function LiveRouteContent() {
  const { state, signOut, retry } = useLiveAuth()
  const { pathname } = useLocation()
  if (state.status === 'loading') return <main className="content stack" role="status">Loading your session…</main>
  if (state.status === 'signed-out') {
    return pathname === '/login' ? <LiveSignIn /> : <Navigate to="/login" replace />
  }
  if (state.status !== 'ready') {
    const message = state.status === 'expired' ? 'Your session has expired. Sign in again.'
      : state.status === 'denied' ? 'Your account does not have access to this workspace.'
      : state.status === 'signout-failed' ? 'Sign-out could not be completed. Retry before leaving this device.'
      : 'The workspace is unavailable. Check your connection and retry.'
    return <main className="content stack">
      <h1>Workspace access</h1>
      <ErrorState message={message} onRetry={state.status === 'unavailable' ? retry : undefined} />
      <Button variant="secondary" onClick={() => void signOut()}>
        {state.status === 'signout-failed' ? 'Retry sign-out' : 'Sign out'}
      </Button>
    </main>
  }
  const roleHome = home(state.profile.role)
  if (pathname === '/login') return <Navigate to={roleHome} replace />
  const allowed = state.profile.role === 'worker'
    ? /^\/tasks(?:\/|$)/.test(pathname)
    : pathname === roleHome || pathname.startsWith(roleHome + '/')
  if (!allowed) return <main className="content stack">
    <h1>Permission denied</h1><p>This route is unavailable for your account.</p>
    <Button variant="secondary" onClick={() => void signOut()}>Sign out</Button>
    <a className="button secondary" href={roleHome}>Return to your workspace</a>
  </main>
  return <Suspense fallback={<RouteLoading />}><LiveWorkspace /></Suspense>
}

export function LiveRoutes() {
  return <Providers><LiveAuthProvider>
    <Routes><Route path="*" element={<LiveRouteContent />} /></Routes>
  </LiveAuthProvider></Providers>
}
