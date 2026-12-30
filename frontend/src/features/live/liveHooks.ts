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
      } else if ([413, 415, 422].includes(status)) attempt.current = null
      setError(describeError(e))
      return undefined
    } finally {
      pending.current = false
      setBusy(false)
    }
  }
  return { run, busy, error }
}

export function describeError(error: unknown) {
  if (!(error instanceof ApiError)) return 'The request could not be confirmed. Retry the same action to reuse its request key.'
  if (error.status === 401) return 'Your session expired or is unauthorized. Sign out and sign in again; inspect saved evidence before retrying.'
  if (error.status === 403) return 'Permission or processing consent was denied. Check the task policy; manual entry remains available where permitted.'
  if (error.status === 404) return 'This resource is unavailable or belongs to another assignment.'
  if (error.status === 409) return error.code === 'duplicate_evidence'
    ? 'Duplicate evidence: this source is already registered. Inspect the accepted sources before retrying.'
    : 'The record changed or the action is blocked. Review the refreshed state before retrying.'
  if (error.status === 413) return 'The upload is empty or too large. Choose a supported file up to 10 MB.'
  if ([415, 422].includes(error.status)) return 'Evidence validation failed. Check file format, quality, selected field and required context. The backend rejected this input.'
  if (error.status === 429) return 'Processing is temporarily rate limited. Keep your evidence and retry later.'
  if (error.status === 503) return 'Processing is unavailable. Saved evidence is retained. Retry later or enter a source-linked observation manually.'
  return 'Connection lost, timed out or upload unconfirmed. Keep the selected file and retry the same action to reuse its request key.'
}
