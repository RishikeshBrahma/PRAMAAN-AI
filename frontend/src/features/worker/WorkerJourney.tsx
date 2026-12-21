import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Button, ConfirmDialog, Select, TextArea, TextInput } from '../../components/controls'
import { EmptyState, Progress } from '../../components/feedback'
import { WorkerShell, PageHeading } from '../../layouts/Layouts'
import { CaptureView } from './CaptureView'
import { useWorker } from './WorkerProvider'
import { fieldLabels, syntheticValues, type CaptureKind, type FieldKey, type WorkerTask } from './fixtures'
import { currentObservation } from './mockStore'
import { demoProfile } from '../tasks/fixtures'
import { ActionLink, Checklist, displayValue, Guidance, ObservationHistory, SourcePanel, WorkerError } from './WorkerComponents'

function fieldFrom(value: string | null): FieldKey {
  return value && Object.hasOwn(fieldLabels, value) ? value as FieldKey : 'width'
}
function Details({ task }: { task: WorkerTask }) {
  const { path, taskRoot } = useWorker()
  const { execute, busy } = useWorker()
  const navigate = useNavigate()
  async function start() {
    if (!task.session && !await execute(task.order.id, { type: 'start', expected: task.order.revision })) return
    navigate(path(task.order.id, 'work'))
  }
  return <WorkerShell actions={<>
    <ActionLink secondary to={taskRoot}>Back to tasks</ActionLink>
    {['submitted', 'reviewed', 'escalated'].includes(task.order.status) && task.review && <ActionLink secondary to={path(task.order.id, 'review')}>Preview dossier</ActionLink>}
    {['submitted', 'reviewed', 'escalated'].includes(task.order.status)
      ? <ActionLink to={path(task.order.id, task.review ? 'feedback' : 'review')}>{task.review ? 'View feedback' : 'View submission'}</ActionLink>
      : <Button disabled={busy} onClick={() => void start()}>{task.session ? 'Resume task' : 'Start task'}</Button>}
  </>}>
    <PageHeading context={task.label + ' · ' + task.order.site} title="Task details"
      description={task.template.name + ' · Synthetic template v' + task.template.version} />
    <WorkerError />
    <section className="panel stack-sm"><h2>Task scope</h2><p>Collect the prescribed measurements and supporting sources for this synthetic example.</p></section>
    <Checklist task={task} />
    <p className="eyebrow">Synthetic example · Not an official task</p>
  </WorkerShell>
}
function Work({ task }: { task: WorkerTask }) {
  const { path, taskRoot } = useWorker()
  const session = task.session
  if (!session) return <Details task={task} />
  const next = session.next_action
  const field = fieldFrom(next?.field_key ?? null)
  const nextView = next?.type === 'confirm'
    ? (task.checklist.find((r) => r.key === field)?.state === 'conflicting' ? 'conflict' : 'confirm')
    : next?.type === 'submit' ? 'review' : 'capture'
  const nextParams: Record<string, string> = nextView === 'capture' ? { field, kind: next?.type === 'request_document' ? 'document' : 'text' } : { field }
  return <WorkerShell actions={<ActionLink to={path(task.order.id, 'checklist')}>Review checklist</ActionLink>}>
    <PageHeading context={task.label + ' · ' + task.order.site} title="Guided task"
      description={task.template.name + ' · Saved in local preview'} />
    <WorkerError />
    <Progress value={session.completed} total={session.required} />
    {session.status === 'rework_requested' && <Guidance title="Expert requested rework" tone="warning">
      {task.review?.remarks.map((r) => r.text).join(' ') || 'Review the requested corrections.'}
    </Guidance>}
    {session.status === 'submitted' ? <>
      <Guidance title="Submitted for review" tone="success">The dossier is awaiting expert review.</Guidance>
      <ActionLink to={path(task.order.id, 'result')}>View submission</ActionLink>
    </> : <>
      <section className="panel stack-sm"><span className="eyebrow">Next best evidence</span>
        <h2>{next?.instruction ?? 'Review task information'}</h2>
        <p className="muted">Recommendation supplied by the mock session.</p>
        <ActionLink to={path(task.order.id, nextView, nextParams)}>Open recommended action</ActionLink>
      </section>
      <div className="stack-sm">
        <ActionLink to={path(task.order.id, 'capture', { kind: 'audio', field })}>Push to talk</ActionLink>
        <ActionLink secondary to={path(task.order.id, 'capture', { kind: 'text', field })}>Type a note</ActionLink>
        <div className="worker-pair">
          <ActionLink secondary to={path(task.order.id, 'capture', { kind: 'image', field })}>Photo</ActionLink>
          <ActionLink secondary to={path(task.order.id, 'capture', { kind: 'document', field: 'document_reference' })}>Document</ActionLink>
        </div>
        <p className="muted">Microphone and camera capture are not connected. Use a synthetic transcript or select a local file.</p>
      </div>
      <section className="stack-sm"><h2>Recent evidence</h2>
        {task.evidence.length ? <ul className="worker-list">{task.evidence.slice(-3).map((e) =>
          <li key={e.dto.id}><Link className="text-button" to={path(task.order.id, 'source', { evidence: e.dto.id })}>{e.label}</Link></li>)}</ul>
          : <p className="muted">No evidence has been added.</p>}
      </section>
      <Link className="text-button" to={path(task.order.id, 'review')}>Preview dossier</Link>
    </>}
    <Link className="text-button" to={taskRoot}>Back to tasks</Link>
  </WorkerShell>
}
function ChecklistView({ task }: { task: WorkerTask }) {
  const { path } = useWorker()
  return <WorkerShell actions={<>
    <ActionLink secondary to={path(task.order.id, 'review')}>Preview dossier</ActionLink>
    <ActionLink to={path(task.order.id, 'work')}>Resume task</ActionLink>
  </>}>
    <PageHeading context={task.label} title="Task checklist" description="Review each required item and its current status." />
    <Progress value={task.session?.completed ?? 0} total={task.session?.required ?? task.checklist.length} />
    <Checklist task={task} interactive />
  </WorkerShell>
}
function Conflict({ task, field }: { task: WorkerTask; field: FieldKey }) {
  const { path, taskRoot } = useWorker()
  const row = task.checklist.find((r) => r.key === field)
  const candidates = task.observations.filter((o) => row?.observationIds.includes(o.id))
  return <WorkerShell actions={<>
    <ActionLink secondary to={path(task.order.id, 'work')}>Back to task</ActionLink>
    <ActionLink to={path(task.order.id, 'capture', { kind: 'image', field })}>Recapture evidence</ActionLink>
  </>}>
    <PageHeading context={task.label + ' · ' + fieldLabels[field]} title="Resolve conflict"
      description="Sources disagree. Review each source before selecting a value." />
    <Guidance title="Verification required" tone="warning">A worker must confirm the supported value. Earlier observations remain in history.</Guidance>
    {candidates.map((o) => <div className="stack-sm" key={o.id}>
      <SourcePanel task={task} observation={o} />
      <ActionLink secondary to={path(task.order.id, 'confirm', { field, observation: o.id })}>Review {displayValue(o)}</ActionLink>
    </div>)}
    <Link className="text-button" to={taskRoot}>Return to tasks</Link>
  </WorkerShell>
}
function Confirm({ task, field, observation }: { task: WorkerTask; field: FieldKey; observation?: string | null }) {
  const { path, scope } = useWorker()
  const { execute, busy } = useWorker()
  const navigate = useNavigate()
  const obs = observation ? task.observations.find((o) => o.id === observation) : currentObservation(task, field)
  const [correcting, setCorrecting] = useState(false)
  const [value, setValue] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  if (!obs) return <WorkerShell><EmptyState title="Observation unavailable">Return to the task and refresh the checklist.</EmptyState>
    <ActionLink to={path(task.order.id, 'work')}>Back to task</ActionLink></WorkerShell>
  async function confirm(event?: FormEvent) {
    event?.preventDefault()
    if (!obs || !task.session) return
    if (correcting && (!value.trim() || !reason.trim())) { setError('Enter a corrected value and a reason.'); return }
    const revision = Math.max(...task.observations.filter((o) => o.field_key === obs.field_key).map((o) => o.revision))
    const ok = await execute(task.order.id, { type: 'confirm', expected: task.session.revision,
      observationId: obs.id, observationRevision: revision, ...(correcting ? { correction: value, reason } : {}) })
    if (ok) navigate(path(task.order.id, 'work'))
  }
  return <WorkerShell actions={<>
    {correcting ? <Button variant="secondary" onClick={() => setCorrecting(false)}>Cancel correction</Button>
      : <Button variant="secondary" onClick={() => {
        setValue(scope === 'public' ? syntheticValues[field][0]! : String(obs.raw_value ?? ''))
        if (scope === 'public') setReason('Checked synthetic source')
        setCorrecting(true)
      }}>Correct value</Button>}
    {correcting ? <Button type="submit" form="correction" disabled={busy}>Save correction</Button>
      : <Button disabled={busy} onClick={() => void confirm()}>Confirm value</Button>}
  </>}>
    <PageHeading context={task.label + ' · ' + fieldLabels[field]} title={correcting ? 'Correct observation' : 'Confirm observation'}
      description="Check the candidate against its source before confirming." />
    <WorkerError />
    <section className="panel stack-sm"><span className="eyebrow">Candidate value</span>
      <strong className="candidate-value">{displayValue(obs)}</strong>
      <span className="badge attention">Unconfirmed</span>
    </section>
    <SourcePanel task={task} observation={obs} />
    {correcting && <form id="correction" className="stack" onSubmit={(e) => void confirm(e)}>
      {scope === 'public' ? <>
        <Select label="Corrected value" value={value} onChange={(e) => setValue(e.target.value)}>
          {syntheticValues[field].map((item) => <option key={item} value={item}>{item}</option>)}
        </Select>
        <Select label="Reason for correction" value={reason} onChange={(e) => setReason(e.target.value)}>
          <option>Checked synthetic source</option><option>Reviewed synthetic measurement</option>
        </Select>
      </> : <>
        <TextInput label="Corrected value" value={value} onChange={(e) => setValue(e.target.value)} />
        <TextArea label="Reason for correction" value={reason} onChange={(e) => setReason(e.target.value)} />
      </>}
      {error && <div className="field-error" role="alert">{error}</div>}
    </form>}
    <Link className="text-button" to={path(task.order.id, 'work')}>Back to task</Link>
  </WorkerShell>
}
function Review({ task }: { task: WorkerTask }) {
  const { path, taskRoot } = useWorker()
  const { execute, busy } = useWorker()
  const navigate = useNavigate()
  const session = task.session
  const ready = session?.status === 'ready_for_review'
  const reviewerAssigned = !!task.order.reviewer_id
  async function submit() {
    if (session && await execute(task.order.id, { type: 'submit', expected: session.revision }))
      navigate(path(task.order.id, 'result'))
  }
  return <WorkerShell actions={<>
    <ActionLink secondary to={session?.status === 'submitted' ? taskRoot : path(task.order.id, 'work')}>Back to task</ActionLink>
    {ready && reviewerAssigned ? <ConfirmDialog trigger={<Button disabled={busy}>Submit for review</Button>}
      title="Confirm submission" description="Submit this synthetic dossier for independent expert review?"
      onConfirm={() => void submit()} /> : session?.status !== 'submitted' &&
      <Button disabled>Submission blocked</Button>}
  </>}>
    <PageHeading context={task.label + ' · Review'} title="Review dossier" description="Check the current findings and outstanding items." />
    {task.review?.outcome === 'rework_requested' && <Guidance title="Current task preview" tone="warning">
      The prior dossier has expert feedback. This preview shows the current rework checklist.
    </Guidance>}
    <WorkerError />
    {session && <Progress value={session.completed} total={session.required} />}
    <Checklist task={task} />
    {task.checklist.flatMap((r) => {
      const obs = currentObservation(task, r.key)
      return obs ? [<section className="panel stack-sm" key={obs.id}><h3>{r.label}</h3>
        <strong>{displayValue(obs)}</strong><span className="muted">{obs.status}</span>
        <span className="muted">Source · {task.evidence.find((e) => e.dto.id === obs.sources[0]?.evidence_id)?.label ?? 'Unavailable'}</span>
      </section>] : []
    })}
    <ObservationHistory task={task} />
    {ready && !reviewerAssigned ? <Guidance title="Reviewer required" tone="warning">Ask a supervisor to assign an independent expert before submitting.</Guidance>
      : ready ? <Guidance title="Ready for review" tone="success">The mock session reports no unresolved items. Expert review is still required.</Guidance>
      : session?.status !== 'submitted' && <Guidance title="Submission blocked" tone="warning">
        Required information or conflicts remain. Return to the checklist to resolve them.</Guidance>}
  </WorkerShell>
}
function Feedback({ task }: { task: WorkerTask }) {
  const { path, taskRoot } = useWorker()
  return <WorkerShell actions={<>
    <ActionLink secondary to={taskRoot}>Back to tasks</ActionLink>
    {task.review?.outcome === 'rework_requested' && <ActionLink to={path(task.order.id, 'work')}>Resume rework</ActionLink>}
  </>}>
    <PageHeading context={task.label} title="Expert feedback" description="Review the recorded outcome for this dossier." />
    {task.review ? <>
      <Guidance title={task.review.outcome === 'rework_requested' ? 'Rework requested' : task.review.outcome}
        tone={task.review.outcome === 'rework_requested' ? 'warning' : 'info'}>Dossier version {task.report?.version ?? 'unknown'}</Guidance>
      {task.review.remarks.map((r, i) => <section className="panel stack-sm" key={i}><h2>Review remark</h2><p>{r.text}</p></section>)}
    </> : <EmptyState title="No review yet">The dossier is awaiting an assigned expert.</EmptyState>}
  </WorkerShell>
}
function Source({ task, evidenceId }: { task: WorkerTask; evidenceId: string | null }) {
  const { path } = useWorker()
  const evidence = task.evidence.find((e) => e.dto.id === evidenceId)
  return <WorkerShell actions={<ActionLink to={path(task.order.id, 'work')}>Back to task</ActionLink>}>
    <PageHeading context={task.label} title="Original source" description="Source reference retained in the local preview." />
    {evidence ? <section className="panel stack-sm"><h2>{evidence.label}</h2>
      <p>Modality · {evidence.dto.modality}</p>
      {evidence.transcript ? <><span className="eyebrow">Synthetic transcript</span><p className="source-text">{evidence.transcript}</p></>
        : <p className="muted">Original file preview is unavailable after leaving capture. Files are not uploaded or retained.</p>}
    </section> : <EmptyState title="Source unavailable">Return to the task and select a current source.</EmptyState>}
  </WorkerShell>
}
export function WorkerJourney() {
  const { path, taskRoot } = useWorker()
  const { id, view = 'details' } = useParams()
  const [params] = useSearchParams()
  const { tasks, scenario, setScenario } = useWorker()
  const task = tasks.find((t) => t.order.id === id)
  if (scenario === 'denied') return <WorkerShell><PageHeading context="Worker access" title="Permission denied"
    description="Your account cannot access this task." /><ActionLink to={taskRoot}>Back to tasks</ActionLink></WorkerShell>
  if (scenario === 'unavailable') return <WorkerShell><PageHeading context="Worker access" title="Connection unavailable"
    description="Your saved local task remains available when the connection recovers." />
    <Button onClick={() => setScenario('normal')}>Retry connection</Button>
    <ActionLink secondary to={taskRoot}>Back to tasks</ActionLink></WorkerShell>
  if (!task || task.order.worker_id !== demoProfile.id || scenario === 'empty') return <WorkerShell><EmptyState title="Task unavailable">This task is not available in the local preview.</EmptyState>
    <ActionLink to={taskRoot}>Back to tasks</ActionLink></WorkerShell>
  const field = fieldFrom(params.get('field'))
  const kind = params.get('kind')
  if (view === 'details') return <Details task={task} />
  if (!task.session) return <Details task={task} />
  switch (view) {
    case 'work': return <Work task={task} />
    case 'checklist': return <ChecklistView task={task} />
    case 'capture': return kind && ['text', 'audio', 'image', 'document'].includes(kind)
      ? <CaptureView key={kind + field} task={task} kind={kind as CaptureKind} initialField={field} /> : <Details task={task} />
    case 'conflict': return <Conflict task={task} field={field} />
    case 'confirm': return <Confirm key={params.get('observation') ?? field} task={task} field={field} observation={params.get('observation')} />
    case 'review': return <Review task={task} />
    case 'feedback': return <Feedback task={task} />
    case 'source': return <Source task={task} evidenceId={params.get('evidence')} />
    case 'result': return <WorkerShell actions={<ActionLink to={taskRoot}>Return to tasks</ActionLink>}>
      <PageHeading context={task.label} title="Submission result" description="Synthetic dossier submitted for review." />
      {task.report ? <Guidance title="Submitted for review" tone="success">Dossier version {task.report.version}. An expert review is still required.</Guidance>
        : <EmptyState title="No submission">No dossier has been submitted.</EmptyState>}
    </WorkerShell>
    default: return <WorkerShell><EmptyState title="View unavailable">Return to the task to continue.</EmptyState>
      <ActionLink to={path(task.order.id, 'work')}>Back to task</ActionLink></WorkerShell>
  }
}
