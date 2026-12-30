import { publicEnv } from '../../config/env'
import { useState } from 'react'
import { apiGet, apiPost } from '../../api/client'
import type { components } from '../../api/generated'
import { useLiveCommand, useLiveContext } from './liveHooks'

type S = components['schemas']
export function SpeechReview({ sessionId, audioId, field, editable, onCandidate }: {
  sessionId: string; audioId: string; field: string; editable: boolean; onCandidate: (value: S['ObservationInput']) => void
}) {
  const { token } = useLiveContext()
  const command = useLiveCommand()
  const [consent, setConsent] = useState(false)
  const [extractConsent, setExtractConsent] = useState(false)
  const [transcript, setTranscript] = useState<S['Transcript'] | null>(null)
  const [suggestions, setSuggestions] = useState<S['SpeechSuggestions'] | null>(null)
  const params = { session_id: sessionId }
  async function transcribe() {
    const result = await command.run('transcribe-' + audioId, id => apiPost(
      '/sessions/{session_id}/speech/transcriptions/{audio_id}',
      { language: 'unknown', codemix: true, consent: true },
      { token, params: { ...params, audio_id: audioId }, idempotencyKey: id, timeoutMs: 45000 }))
    if (result) setTranscript(result)
  }
  async function extract() {
    if (!transcript || !field) return
    const body = { transcript_id: transcript.id, field_keys: [field], consent: true }
    const result = await command.run(JSON.stringify(body), id => apiPost('/sessions/{session_id}/speech/extract',
      body, { token, params, idempotencyKey: id, timeoutMs: 45000 }))
    if (result) setSuggestions(result)
  }
  const [transcriptId, setTranscriptId] = useState('')
  async function load() {
    const result = await command.run('load-transcript', () => apiGet(
      '/sessions/{session_id}/speech/transcripts/{transcript_id}',
      { token, params: { ...params, transcript_id: transcriptId.trim() } }))
    if (result?.audio_evidence_id === audioId) setTranscript(result)
  }
  return <section className="stack-sm">
    <h3>Speech review</h3>
    <p>{publicEnv.VITE_DATA_MODE === 'local' ? 'Mock service: scripted synthetic transcript, not recognition of your recording.' : 'Processing requires backend authorization; verify all output against the original source.'}</p>
    {command.error && <p role="alert">{command.error}</p>}
    {!transcript && editable && <>
      <label><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} /> I consent to authorized speech processing</label>
      <button type="button" disabled={!consent || command.busy} onClick={() => void transcribe()}>Request transcription</button>
      <label>Existing transcript ID<input value={transcriptId} onChange={e => setTranscriptId(e.target.value)} /></label>
      <button type="button" disabled={!transcriptId.trim() || command.busy} onClick={() => void load()}>Load transcript</button>
    </>}
    {transcript && <>
      <p>Transcript {transcript.id} · audio source {audioId}</p><p>{transcript.text}</p>
      <p>To correct a transcription, edit the candidate value in the source-linked form below. The original transcript remains unchanged.</p>
      {editable && <>
        <label><input type="checkbox" checked={extractConsent} onChange={e => setExtractConsent(e.target.checked)} /> I consent to extraction for {field}</label>
        <button type="button" disabled={!extractConsent || command.busy || !field} onClick={() => void extract()}>Extract suggestions</button>
      </>}
    </>}
    {suggestions && <>
      {suggestions.suggestions.map((s, i) => <div key={i} className="stack-sm"><p>{s.observation.field_key}: {String(s.observation.raw_value)} {s.observation.unit} — unconfirmed</p>
        <p>Sources: {s.observation.sources.map(source => source.evidence_id).join(', ')}</p>
        <button type="button" onClick={() => onCandidate(s.observation)}>Review candidate in form</button></div>)}
      {suggestions.clarifications?.map((q, i) => <p key={i}>{q}</p>)}
      <p>Record verified values in the source-linked observation form below.</p>
    </>}
  </section>
}
