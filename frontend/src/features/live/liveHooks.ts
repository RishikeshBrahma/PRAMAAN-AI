import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../../api/client'
import { useLiveAuth } from '../auth/LiveAuth'

export function useLiveContext() {
  const { state, signOut } = useLiveAuth()
  if (state.status !== 'ready') throw new Error('Authenticated workspace required')
  return { token: state.token, profile: state.profile, signOut,
    key: ['live', state.profile.id] as const }
}

export function useLiveCommand() {
  const { key: queryKey } = useLiveContext()
  const client = useQueryClient()
  const pending = useRef(false)
  const attempt = useRef<{ identity: string | object; key: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run<T>(identity: string | object, action: (key: string) => Promise<T>): Promise<T | undefined> {
    if (pending.current) return undefined
    pending.current = true
    setBusy(true)
    setError('')
    if (!attempt.current || attempt.current.identity !== identity) {
      attempt.current = { identity, key: crypto.randomUUID() }
    }
    try {
      const result = await action(attempt.current.key)
      attempt.current = null
      await client.invalidateQueries({ queryKey })
      return result
    } catch (e) {
      const status = e instanceof ApiError ? e.status : 0
      if (status === 409) {
        attempt.current = null
        await client.invalidateQueries({ queryKey })
        setError('The record changed or the action is blocked. Review the refreshed state before retrying.')
      } else if (status === 401 || status === 403 || status === 404) {
        setError('Access was denied or the record is unavailable.')
      } else if (status === 422 || status === 415) {
        attempt.current = null
        setError('The input was rejected by the task policy. Check the selected field and content.')
      } else {
        setError('The request could not be confirmed. Retry the same action to reuse its request key.')
      }
      return undefined
    } finally {
      pending.current = false
      setBusy(false)
    }
  }
  return { run, busy, error }
}

export function describeError(error: unknown) {
  if (error instanceof ApiError && [401, 403, 404].includes(error.status)) {
    return 'Access was denied or the record is unavailable.'
  }
  return 'The workspace could not be loaded. Check the connection and retry.'
}
