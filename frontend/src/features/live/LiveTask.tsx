import { useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiAction, apiDownload, apiGet, apiPost, apiUpload } from '../../api/client'
import type { components } from '../../api/generated'
import { Button, Select, TextArea, TextInput } from '../../components/controls'
import { ErrorState, Notice, Progress, Skeleton } from '../../components/feedback'
import { PageHeading } from '../../layouts/Layouts'
import { describeError, useLiveCommand, useLiveContext } from './liveHooks'
import { downloadFile } from './liveFiles'
import { MobileCapture } from './MobileCapture'
import { SpeechReview } from './SpeechReview'
import { TaskCopilot } from './TaskCopilot'
import { MediaReview } from './MediaReview'

type Schema = components['schemas']
function valueText(value: unknown) {
  return typeof value === 'string' || typeof value === 'number' ? String(value) : '—'
}
function Details({ orderId }: { orderId: string }) {
  const { token, key } = useLiveContext()
  const navigate = useNavigate()
  const command = useLiveCommand()
  const orders = useQuery({ queryKey: [...key, 'my-orders'],
    queryFn: ({ signal }) => apiGet('/work-orders/my', { token, signal, timeoutMs: 90000 }) })
  const order = orders.data?.find(o => o.id === orderId)
  async function open() {
    const session = await command.run('open-' + orderId, id => apiAction('/work-orders/{order_id}/start',
      { token, params: { order_id: orderId }, idempotencyKey: id, timeoutMs: 45000 }))
    if (session) navigate('/tasks/' + orderId + '/' + session.id)
  }
  if (orders.isPending) return <Skeleton />
  if (orders.isError) return <ErrorState message={describeError(orders.error)} onRetry={() => void orders.refetch()} />
  if (!order) return <ErrorState message="Task unavailable or access denied." />
  return <>
    <PageHeading context={order.site} title="Task details" description={'Status · ' + order.status} />
    {command.error && <ErrorState message={command.error} />}
    <Button disabled={command.busy} onClick={() => void open()}>{order.status === 'assigned' ? 'Start task' : 'Open task'}</Button>
    <Link className="button secondary" to="/tasks">Back to tasks</Link>
  </>
}

function SessionView({ orderId, sessionId }: { orderId: string; sessionId: string }) {
  const { token, key } = useLiveContext()
  const command = useLiveCommand()
  const params = { session_id: sessionId }
  const session = useQuery({ queryKey: [...key, sessionId, 'session'],
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}', { token, params, signal, timeoutMs: 90000 }) })
  const preview = useQuery({ queryKey: [...key, sessionId, 'preview'],
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}/reports/preview', { token, params, signal, timeoutMs: 90000 }) })
  const templates = useQuery({ queryKey: [...key, 'templates'],
    queryFn: ({ signal }) => apiGet('/templates', { token, signal, timeoutMs: 90000 }) })
  const history = useQuery({ queryKey: [...key, sessionId, 'reports'],
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}/reports', { token, params, signal, timeoutMs: 90000 }) })
  const [field, setField] = useState('')
  const [note, setNote] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [captureVersion, setCaptureVersion] = useState(0)
  const [modality, setModality] = useState<'image' | 'document' | 'audio'>('document')
  const [candidate, setCandidate] = useState<Schema['ObservationInput'] | null>(null)
  const [uploadStatus, setUploadStatus] = useState('')
  const [source, setSource] = useState('')
  const [value, setValue] = useState('')
  const [unit, setUnit] = useState('')
  const [correction, setCorrection] = useState(false)
  const [correctId, setCorrectId] = useState('')
  const [correctValue, setCorrectValue] = useState('')
  const [correctReason, setCorrectReason] = useState('')
  const [asset, setAsset] = useState('')
  const [measurement, setMeasurement] = useState('')
  const [period, setPeriod] = useState('')
  const [showGraph, setShowGraph] = useState(false)
  const [showPreview, setShowPreview] = useState(false)
  const [reason, setReason] = useState<'outside_authority' | 'unresolved_evidence'>('unresolved_evidence')
  const uploadIdentity = useMemo(() => ({ file, field, modality, correction }), [file, field, modality, correction])
  const graph = useQuery({ queryKey: [...key, sessionId, 'graph'], enabled: showGraph,
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}/evidence-graph', { token, params, signal, timeoutMs: 90000 }) })
  if (session.isPending || preview.isPending || templates.isPending) return <Skeleton label="Loading task state" />
  if (session.isError || preview.isError || templates.isError) return <ErrorState message={describeError(session.error ?? preview.error ?? templates.error)}
    onRetry={() => { void session.refetch(); void preview.refetch(); void templates.refetch() }} />
  if (session.data.order_id !== orderId) return <ErrorState message="Task unavailable or access denied." />
  const task = session.data
  const report = preview.data
  const fields = (templates.data.find(t => t.id === report.template.id)?.fields ?? [])
    .filter((f): f is Record<string, unknown> & { key: string } => typeof f.key === 'string')
  const selectedField = fields.find(f => f.key === field)?.key ?? fields[0]?.key ?? ''
  const evidence = report.evidence
  const superseded = new Set(report.observations.map(o => o.supersedes_id).filter(Boolean))
  const editable = !['submitted', 'reviewed', 'escalated'].includes(task.status)
  async function saveNote(e: FormEvent) {
    e.preventDefault()
    if (!selectedField || !note.trim()) return
    const body: Schema['TextEvidence'] = { text: note, field_keys: [selectedField],
      purpose: correction ? 'human_correction' : 'task_evidence' }
    if (await command.run(JSON.stringify(body), id => apiPost('/sessions/{session_id}/text', body,
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))) setNote('')
  }
  async function upload(e: FormEvent) {
    e.preventDefault()
    if (!file || !selectedField) return
    setUploadStatus('Uploading to the local or configured backend; acceptance is pending.')
    const body = new FormData()
    body.append('file', file); body.append('modality', modality); body.append('field_keys', selectedField)
    body.append('purpose', correction ? 'human_correction' : 'task_evidence')
    if (await command.run(uploadIdentity, id => apiUpload('/sessions/{session_id}/evidence', body,
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))) { setFile(null); setCaptureVersion(v => v + 1); setUploadStatus('Accepted by backend. Inspect Evidence sources below.') }
    else setUploadStatus('Upload not confirmed. The selected file is retained in memory for retry.')
  }
  async function record(e: FormEvent) {
    e.preventDefault()
    const sourceRecord = evidence.find(item => item.id === source)
    if (!sourceRecord || !selectedField || !value.trim()) return
    const spec = fields.find(f => f.key === selectedField)
    const raw = spec?.kind === 'number' && Number.isFinite(Number(value)) ? Number(value) : value
    const body: Schema['ObservationInput'] = { ...(candidate ?? {}), field_key: selectedField, raw_value: raw,
      unit: unit || undefined, context: { asset_id: asset || null, measurement_type: measurement || null, period: period || null },
      sources: candidate?.sources ?? [{ evidence_id: sourceRecord.id, modality: sourceRecord.modality }] }
    if (await command.run(JSON.stringify(body), id => apiPost('/sessions/{session_id}/observations', body,
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))) { setValue(''); setUnit(''); setCandidate(null) }
  }
  function reviewCandidate(next: Schema['ObservationInput']) {
    setCandidate(next); setField(next.field_key); setSource(next.sources[0]?.evidence_id ?? '')
    setValue(valueText(next.raw_value)); setUnit(next.unit ?? '')
    setAsset(next.context?.asset_id ?? ''); setMeasurement(next.context?.measurement_type ?? ''); setPeriod(next.context?.period ?? '')
    document.getElementById('observation-form')?.scrollIntoView({ behavior: 'instant', block: 'center' })
    document.getElementById('observation-value')?.focus()
  }
  async function confirm(obs: Schema['Observation']) {
    const revision = Math.max(...report.observations.filter(o => o.field_key === obs.field_key).map(o => o.revision))
    await command.run('confirm-' + obs.id + '-' + revision, id => apiPost('/sessions/{session_id}/confirmations',
      { observation_id: obs.id, expected_revision: revision, decision: 'confirm' },
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))
  }
  async function correct(e: FormEvent, obs: Schema['Observation']) {
    e.preventDefault()
    const revision = Math.max(...report.observations.filter(o => o.field_key === obs.field_key).map(o => o.revision))
    const spec = fields.find(f => f.key === obs.field_key)
    const raw = spec?.kind === 'number' && Number.isFinite(Number(correctValue)) ? Number(correctValue) : correctValue
    const body: Schema['Confirmation'] = { observation_id: obs.id, expected_revision: revision,
      decision: 'correct', corrected_value: raw, reason: correctReason }
    if (await command.run(JSON.stringify(body), id => apiPost('/sessions/{session_id}/confirmations', body,
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))) {
      setCorrectId(''); setCorrectValue(''); setCorrectReason('')
    }
  }
  async function submit() {
    await command.run('submit-' + task.revision, id => apiPost('/sessions/{session_id}/submit',
      { expected_revision: task.revision, allow_unresolved: false },
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))
  }
  async function escalate() {
    await command.run('escalate-' + task.revision + reason, id => apiPost('/sessions/{session_id}/workflow',
      { kind: 'escalate', expected_revision: task.revision, reason },
      { token, params, idempotencyKey: id, timeoutMs: 45000 }))
  }
  async function original(id: string) {
    try {
      const blob = await apiDownload('/sessions/{session_id}/evidence/{evidence_id}/original',
        { token, params: { ...params, evidence_id: id }, timeoutMs: 45000 })
      await downloadFile(blob, 'evidence')
    } catch { await command.run('read-error', async () => { throw new Error('Read failed') }) }
  }
  return <>
    <PageHeading context={'Task / ' + orderId} title="Guided task" description={'Session status · ' + task.status} />
    <TaskCopilot sessionId={sessionId} revision={task.revision} />
    <Progress value={task.completed} total={task.required} />
    {command.error && <ErrorState message={command.error} />}
    {task.next_action && <section className="panel stack-sm"><h2>Next best evidence</h2>
      <p>{task.next_action.instruction}</p><p className="muted">{task.next_action.reason}</p></section>}
    <section className="panel stack-sm"><h2>Checklist and validation</h2>
      {fields.map(f => <p key={f.key}>{f.key} · {report.snapshot.canonical[f.key] ? 'Canonical finding recorded' : 'Review required'}</p>)}
      {report.unresolved.map((issue, i) => <Notice key={i}>{issue}</Notice>)}
    </section>
    {editable && <section className="panel stack"><h2>Collect evidence</h2>
      <Select label="Task field" value={selectedField} onChange={e => { setField(e.target.value); setSource(''); setCandidate(null) }}>
        {fields.map(f => <option key={f.key} value={f.key}>{f.key}</option>)}
      </Select>
      <label><input type="checkbox" checked={correction} onChange={e => setCorrection(e.target.checked)} /> Human correction</label>
      <form className="stack-sm" onSubmit={e => void saveNote(e)}>
        <TextArea label="Typed evidence" value={note} onChange={e => setNote(e.target.value)} required />
        <Button type="submit" disabled={command.busy}>Save note</Button>
      </form>
      <form className="stack-sm" onSubmit={e => void upload(e)}>
        <MobileCapture key={captureVersion} busy={command.busy} onFile={(next, kind) => { setFile(next); setModality(kind) }} />
        <Button type="submit" disabled={command.busy || !file}>Upload file</Button>
        {command.busy && file && <div role="progressbar" aria-label="Upload in progress">Waiting for backend acceptance…</div>}
        {uploadStatus && <p role="status">{uploadStatus}</p>}
      </form>
      <p className="muted">Capture stays on this device until upload. Review privacy before uploading.</p>
    </section>}
    <section className="panel stack-sm"><h2>Evidence sources</h2>
      {!evidence.length && <p>No evidence recorded.</p>}
      {evidence.map(e => <div key={e.id}><span>{e.modality} · {e.id}</span>
        <p className="muted">Quality · {e.quality_status ?? 'Not assessed'}{e.quality_signals?.length ? ' · ' + e.quality_signals.join(', ') : ''}</p>
        <Button variant="secondary" onClick={() => void original(e.id)}>Download original</Button>
        {e.modality === 'audio' && <SpeechReview sessionId={sessionId} audioId={e.id} field={selectedField} editable={editable} onCandidate={reviewCandidate} />}
        {editable && (e.modality === 'image' || e.modality === 'document') &&
          <MediaReview sessionId={sessionId} id={e.id} kind={e.modality} field={selectedField} onCandidate={reviewCandidate} />}
      </div>)}
    </section>
    {editable && evidence.length > 0 && <form id="observation-form" className="panel stack" onSubmit={e => void record(e)}>
      <h2>Record a source-linked observation</h2>
      <Select label="Observation field" value={selectedField} onChange={e => { setField(e.target.value); setCandidate(null) }}>
        {fields.map(f => <option key={f.key} value={f.key}>{f.key}</option>)}
      </Select>
      <Select label="Source" value={source} onChange={e => { setSource(e.target.value); setCandidate(null) }} required>
        <option value="">Select evidence</option>{evidence.map(e => <option key={e.id} value={e.id}>{e.modality} · {e.id}</option>)}
      </Select>
      <TextInput id="observation-value" label="Observed value" value={value} onChange={e => setValue(e.target.value)} required />
      <TextInput label="Unit, if applicable" value={unit} onChange={e => setUnit(e.target.value)} />
      {fields.find(f => f.key === selectedField)?.require_context === true && <>
        <TextInput label="Asset reference" value={asset} onChange={e => setAsset(e.target.value)} required />
        <TextInput label="Measurement type" value={measurement} onChange={e => setMeasurement(e.target.value)} required />
        <TextInput label="Period" value={period} onChange={e => setPeriod(e.target.value)} required />
      </>}
      <Button type="submit" disabled={command.busy}>Record observation</Button>
    </form>}
    <section className="panel stack-sm"><h2>Observations</h2>
      {report.observations.map(o => <div className="stack-sm" key={o.id}>
        <p>{o.field_key} · {valueText(o.normalized_value ?? o.raw_value)} {o.unit ?? ''} · {superseded.has(o.id) ? 'Historical' : o.status}</p>
        <p className="muted">Sources · {o.sources.map(s => s.evidence_id).join(', ')}</p>
        {editable && !superseded.has(o.id) && ['unconfirmed', 'conflicting'].includes(o.status) &&
          <Button variant="secondary" disabled={command.busy} onClick={() => void confirm(o)}>Confirm value</Button>}
        {editable && !superseded.has(o.id) && ['unconfirmed', 'conflicting', 'confirmed'].includes(o.status) &&
          <Button variant="secondary" onClick={() => { setCorrectId(o.id); setCorrectValue(valueText(o.raw_value)); setCorrectReason('') }}>Correct value</Button>}
        {correctId === o.id && <form className="stack-sm" onSubmit={e => void correct(e, o)}>
          <TextInput label="Corrected value" value={correctValue} onChange={e => setCorrectValue(e.target.value)} required />
          <TextArea label="Correction reason" value={correctReason} onChange={e => setCorrectReason(e.target.value)} required />
          <Button type="submit" disabled={command.busy}>Save correction</Button>
          <Button variant="secondary" onClick={() => setCorrectId('')}>Cancel</Button>
        </form>}
      </div>)}
    </section>
    {history.isError && <ErrorState message={describeError(history.error)} onRetry={() => void history.refetch()} />}
    {!!history.data?.length && <section className="panel stack-sm"><h2>Submitted dossiers and feedback</h2>
      {history.data.map(r => <div key={r.id}><p>Version {r.version} · {r.review?.outcome ?? 'Awaiting review'}</p>
        {r.review?.remarks.map((remark, i) => <p key={i}>{remark.text}</p>)}</div>)}
    </section>}
    <Button variant="secondary" onClick={() => setShowGraph(!showGraph)}>{showGraph ? 'Hide' : 'View'} evidence graph</Button>
    {showGraph && (graph.isPending ? <Skeleton /> : graph.isError ? <ErrorState message={describeError(graph.error)} onRetry={() => void graph.refetch()} />
      : <pre className="panel overflow-auto">{JSON.stringify(graph.data, null, 2)}</pre>)}
    <Button variant="secondary" onClick={() => setShowPreview(!showPreview)}>{showPreview ? 'Hide' : 'Preview'} dossier</Button>
    {showPreview && <section className="panel stack-sm"><h2>Dossier preview</h2>
      <p>{report.complete ? 'Ready for review' : 'Unresolved items remain'}</p>
      {report.unresolved.map((x, i) => <p key={i}>{x}</p>)}</section>}
    {task.status === 'ready_for_review' && <Button disabled={command.busy} onClick={() => void submit()}>Submit for expert review</Button>}
    {editable && <details className="panel stack-sm"><summary>Request qualified review</summary>
      <Select label="Reason" value={reason} onChange={e => setReason(e.target.value as typeof reason)}>
        <option value="unresolved_evidence">Unresolved evidence</option><option value="outside_authority">Outside authority</option>
      </Select><Button disabled={command.busy} onClick={() => void escalate()}>Escalate</Button>
    </details>}
    {task.status === 'escalated' && <Notice>Escalated for qualified review.</Notice>}
    <Link className="button secondary" to="/tasks">Back to tasks</Link>
  </>
}
export function LiveTask() {
  const { orderId, sessionId } = useParams()
  if (!orderId) return <ErrorState message="Task unavailable." />
  return sessionId ? <SessionView key={sessionId} orderId={orderId} sessionId={sessionId} /> : <Details orderId={orderId} />
}
