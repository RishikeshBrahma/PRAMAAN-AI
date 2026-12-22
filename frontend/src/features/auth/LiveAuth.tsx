import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import type { Session } from '@supabase/supabase-js'
import { z } from 'zod'
import { ApiError, apiGet } from '../../api/client'
import type { Profile } from '../../api/types'
import { supabase } from '../../auth/supabase'

const profileSchema = z.object({
  id: z.string().min(1),
  role: z.enum(['admin', 'supervisor', 'worker', 'expert']),
  display_name: z.string().optional(),
})

type AuthState =
  | { status: 'loading' | 'signed-out' | 'expired' | 'unavailable' | 'denied' | 'signout-failed' }
  | { status: 'ready'; profile: Profile; token: string }

type AuthContext = {
  state: AuthState
  signIn: (email: string, password: string) => Promise<string | null>
  signOut: () => Promise<void>
  retry: () => void
}

const Context = createContext<AuthContext | null>(null)

export function LiveAuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient()
  const [state, setState] = useState<AuthState>({ status: 'loading' })
  const generation = useRef(0)
  const eventVersion = useRef(0)
  const identity = useRef<string | null>(null)
  const sessionRef = useRef<Session | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const signingOut = useRef(false)

  const clear = useCallback(() => {
    generation.current++
    eventVersion.current++
    abortRef.current?.abort()
    identity.current = null
    sessionRef.current = null
    queries.clear()
  }, [queries])

  const acceptSession = useCallback(async (session: Session | null) => {
    if (signingOut.current) return
    const current = ++generation.current
    abortRef.current?.abort()
    if (!session) {
      clear()
      setState({ status: 'signed-out' })
      return
    }
    if (identity.current !== session.user.id) queries.clear()
    identity.current = session.user.id
    sessionRef.current = session
    if (session.expires_at && session.expires_at * 1000 <= Date.now()) {
      clear()
      setState({ status: 'expired' })
      return
    }
    setState(previous => previous.status === 'ready' && previous.profile.id === session.user.id
      ? previous : { status: 'loading' })
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const result = profileSchema.safeParse(await apiGet('/me', {
        token: session.access_token, signal: controller.signal, timeoutMs: 30000,
      }))
      if (current !== generation.current) return
      if (!result.success || result.data.id !== session.user.id) {
        queries.clear()
        setState({ status: 'denied' })
        return
      }
      setState({ status: 'ready', profile: result.data, token: session.access_token })
    } catch (error) {
      if (current !== generation.current) return
      queries.clear()
      if (error instanceof ApiError && error.status === 401) {
        setState({ status: 'expired' })
      } else if (error instanceof ApiError && error.status === 403) {
        setState({ status: 'denied' })
      } else {
        setState({ status: 'unavailable' })
      }
    }
  }, [clear, queries])

  useEffect(() => {
    let active = true
    const generationRef = generation
    if (!supabase) {
      void Promise.resolve().then(() => { if (active) setState({ status: 'unavailable' }) })
      return () => { active = false }
    }
    let eventSeen = false
    const timers = new Set<ReturnType<typeof setTimeout>>()
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      eventSeen = true
      const version = ++eventVersion.current
      // Run API work after the SDK releases its auth lock.
      const timer = setTimeout(() => {
        timers.delete(timer)
        if (active && version === eventVersion.current) void acceptSession(session)
      }, 0)
      timers.add(timer)
    })
    void supabase.auth.getSession().then(({ data, error }) => {
      if (!active || eventSeen) return
      if (error) setState({ status: 'unavailable' })
      else void acceptSession(data.session)
    }).catch(() => { if (active && !eventSeen) setState({ status: 'unavailable' }) })
    return () => {
      active = false
      subscription.unsubscribe()
      timers.forEach(clearTimeout)
      generationRef.current++
      abortRef.current?.abort()
    }
  }, [acceptSession])

  const signIn = useCallback(async (email: string, password: string) => {
    if (!supabase) return 'Authentication is not configured.'
    signingOut.current = false
    try {
      const { data, error } = await supabase.auth.signInWithPassword({ email, password })
      if (error || !data.session) {
        return error && ('status' in error) && error.status === 400
          ? 'Email or password is incorrect.' : 'Sign-in is unavailable. Try again.'
      }
      await acceptSession(data.session)
      return null
    } catch {
      return 'Sign-in is unavailable. Try again.'
    }
  }, [acceptSession])

  const signOut = useCallback(async () => {
    signingOut.current = true
    clear()
    setState({ status: 'loading' })
    try {
      const result = await supabase?.auth.signOut({ scope: 'local' })
      if (result?.error) throw new Error('Sign-out failed')
      signingOut.current = false
      setState({ status: 'signed-out' })
    } catch {
      setState({ status: 'signout-failed' })
    }
  }, [clear])

  const retry = useCallback(() => {
    if (sessionRef.current) void acceptSession(sessionRef.current)
    else if (supabase) {
      setState({ status: 'loading' })
      void supabase.auth.getSession().then(({ data, error }) => {
        if (error) setState({ status: 'unavailable' })
        else void acceptSession(data.session)
      }).catch(() => setState({ status: 'unavailable' }))
    }
  }, [acceptSession])

  return <Context.Provider value={{ state, signIn, signOut, retry }}>{children}</Context.Provider>
}

export function useLiveAuth() {
  const value = useContext(Context)
  if (!value) throw new Error('LiveAuthProvider is required')
  return value
}
