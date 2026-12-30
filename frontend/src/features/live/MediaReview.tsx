import { publicEnv } from '../../config/env'
import { useState } from 'react'
import { apiPost } from '../../api/client'
import type { components } from '../../api/generated'
import { useLiveCommand, useLiveContext } from './liveHooks'

type S = components['schemas']
export function MediaReview({ sessionId, id, kind, field, onCandidate }: {
  sessionId: string; id: string; kind: 'image' | 'document'; field: string; onCandidate: (value: S['ObservationInput']) => void
}) {
  const { token } = useLiveContext()
  const command = useLiveCommand()
  const [result, setResult] = useState<S['DocumentAnalysis'] | S['ImageAnalysis'] | null>(null)
  async function analyze() {
    const body = { field_keys: [field], allow_external: false, max_external_calls: 1, record_candidates: false }
    const options = { token, idempotencyKey: '', timeoutMs: 90000 }
    const response = await command.run<S['DocumentAnalysis'] | S['ImageAnalysis']>(kind + id + field, key => kind === 'image'
      ? apiPost('/sessions/{session_id}/images/{image_id}/analyze', body,
        { ...options, idempotencyKey: key, params: { session_id: sessionId, image_id: id } })
      : apiPost('/sessions/{session_id}/documents/{document_id}/analyze', body,
        { ...options, idempotencyKey: key, params: { session_id: sessionId, document_id: id } }))
    if (response) setResult(response)
  }
  return <section className="stack-sm">
    <p>{publicEnv.VITE_DATA_MODE === 'local' && kind === 'image' ? 'Mock image OCR: scripted synthetic length. Not recognition of your photograph.' : 'Local document/image processing. Verify every candidate against the retained source.'}</p>
    <button type="button" disabled={!field || command.busy} onClick={() => void analyze()}>Analyze selected field locally</button>
    {command.error && <p role="alert">{command.error}</p>}
    {result && <>
      {result.candidates?.map((candidate, i) => <div key={i} className="stack-sm"><p>{candidate.observation.field_key}: {String(candidate.observation.raw_value)} — unconfirmed</p>
        <p>Sources: {candidate.observation.sources.map(source => source.evidence_id).join(', ')}</p>
        <button type="button" onClick={() => onCandidate(candidate.observation)}>Review candidate in form</button></div>)}
      {result.recommendations?.map((text, i) => <p key={'recommendation-' + i}>{text}</p>)}
      {'missing_fields' in result && result.missing_fields?.map(f => <p key={f}>Missing field: {f}</p>)}
      {'ambiguous_fields' in result && result.ambiguous_fields?.map(f => <p key={f}>Ambiguous field: {f}</p>)}
    </>}
  </section>
}

