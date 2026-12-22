import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiDownload, apiGet, apiPost } from '../../api/client'
import type { components } from '../../api/generated'
import { Button, Select, TextArea, TextInput } from '../../components/controls'
import { EmptyState, ErrorState, Skeleton } from '../../components/feedback'
import { PageHeading } from '../../layouts/Layouts'
import { describeError, useLiveCommand, useLiveContext } from './liveHooks'
import { downloadFile } from './liveFiles'

type Schema = components['schemas']
type ManagementRole = 'supervisor' | 'expert' | 'admin'
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function SessionInspection() {
  const { token, key } = useLiveContext()
  const [input, setInput] = useState('')
  const [id, setId] = useState('')
  const session = useQuery({ queryKey: [...key, 'inspect-session', id], enabled: !!id,
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}', { token, params: { session_id: id }, signal, timeoutMs: 90000 }) })
  const reports = useQuery({ queryKey: [...key, 'inspect-reports', id], enabled: !!id,
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}/reports', { token, params: { session_id: id }, signal, timeoutMs: 90000 }) })
  return <section className="panel stack-sm">
    <h2>Inspect a session</h2>
    <p className="muted">Enter a session ID obtained through an authorized channel. Order listings do not include session IDs.</p>
    <form className="stack-sm" onSubmit={e => { e.preventDefault(); if (uuid.test(input.trim())) setId(input.trim()) }}>
      <TextInput label="Session UUID" value={input} onChange={e => setInput(e.target.value)}
        pattern={uuid.source.slice(1, -1)} required />
      <Button type="submit">Load session</Button>
    </form>
    {id && (session.isPending ? <Skeleton /> : session.isError
      ? <ErrorState message={describeError(session.error)} onRetry={() => void session.refetch()} />
      : <><p>Status · {session.data.status}</p><p>Progress · {session.data.completed} of {session.data.required}</p>
        {session.data.next_action && <p>{session.data.next_action.instruction}</p>}
        {session.data.issues.map((issue, i) => <p key={i}>{JSON.stringify(issue)}</p>)}</>)}
    {id && (reports.isPending ? <Skeleton /> : reports.isError
      ? <ErrorState message={describeError(reports.error)} onRetry={() => void reports.refetch()} />
      : reports.data.map(report => <p key={report.id}>Dossier v{report.version} · {report.review?.outcome ?? report.status} · {report.id}</p>))}
  </section>
}

function Orders() {
  const { token, key } = useLiveContext()
  const command = useLiveCommand()
  const orders = useQuery({ queryKey: [...key, 'orders'],
    queryFn: ({ signal }) => apiGet('/work-orders', { token, signal, timeoutMs: 90000 }) })
  const templates = useQuery({ queryKey: [...key, 'templates'],
    queryFn: ({ signal }) => apiGet('/templates', { token, signal, timeoutMs: 90000 }) })
  const [template, setTemplate] = useState('')
  const [site, setSite] = useState('')
  const [priority, setPriority] = useState<'low' | 'medium' | 'high'>('low')
  const [workers, setWorkers] = useState<Record<string, string>>({})
  const [reviewers, setReviewers] = useState<Record<string, string>>({})
  const [created, setCreated] = useState<string | null>(null)
  const [notice, setNotice] = useState('')
  async function create(e: FormEvent) {
    e.preventDefault()
    const body: Schema['CreateOrder'] = { template_id: template, site, priority }
    const result = await command.run(JSON.stringify(body), id => apiPost('/work-orders', body,
      { token, idempotencyKey: id, timeoutMs: 45000 }))
    if (result) { setCreated(result.id); setSite(''); setNotice('Order created. Assign it using its saved ID.') }
  }
  async function assign(e: FormEvent, id: string, kind: 'worker' | 'reviewer') {
    e.preventDefault()
    const user = (kind === 'worker' ? workers[id] ?? '' : reviewers[id] ?? '').trim()
    if (!uuid.test(user)) { setNotice('Enter an authorized user UUID.'); return }
    const result = await command.run(kind + id + user, key => kind === 'worker'
      ? apiPost('/work-orders/{order_id}/assign', { worker_id: user },
        { token, params: { order_id: id }, idempotencyKey: key, timeoutMs: 45000 })
      : apiPost('/work-orders/{order_id}/reviewer', { reviewer_id: user },
        { token, params: { order_id: id }, idempotencyKey: key, timeoutMs: 45000 }))
    if (result) {
      setNotice(kind === 'worker' ? 'Worker assigned.' : 'Reviewer assigned.')
      if (kind === 'worker') setWorkers(previous => ({ ...previous, [id]: '' }))
      else setReviewers(previous => ({ ...previous, [id]: '' }))
    }
  }
  const selected = orders.data?.find(o => o.id === created)
  return <>
    <PageHeading context="Supervisor / Work orders" title="Work orders" description="Manage authorized work orders and assignments." />
    {command.error && <ErrorState message={command.error} />}
    {notice && <p role="status">{notice}</p>}
    {templates.isPending ? <Skeleton /> : templates.isError ? <ErrorState message={describeError(templates.error)} onRetry={() => void templates.refetch()} />
      : <form className="panel stack" onSubmit={e => void create(e)}>
        <h2>Create work order</h2>
        <Select label="Task template" value={template} onChange={e => setTemplate(e.target.value)} required>
          <option value="">Select template</option>{templates.data.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
        </Select>
        <TextInput label="Site" value={site} onChange={e => setSite(e.target.value)} required maxLength={200} />
        <Select label="Priority" value={priority} onChange={e => setPriority(e.target.value as typeof priority)}>
          <option>low</option><option>medium</option><option>high</option>
        </Select>
        <Button type="submit" disabled={command.busy}>Create order</Button>
      </form>}
    {selected && <p>Selected order · {selected.id}</p>}
    <h2>Authorized orders</h2>
    {orders.isPending ? <Skeleton /> : orders.isError ? <ErrorState message={describeError(orders.error)} onRetry={() => void orders.refetch()} />
      : !orders.data.length ? <EmptyState title="No orders">Create an order to begin.</EmptyState>
      : orders.data.map(order => <article key={order.id} className="panel stack">
        <h2>{order.site}</h2><p>{order.id} · {order.status}</p>
        <p>Worker · {order.worker_id ?? 'Unassigned'}</p><p>Reviewer · {order.reviewer_id ?? 'Unassigned'}</p>
        {['created', 'assigned'].includes(order.status) && <form className="stack-sm" onSubmit={e => void assign(e, order.id, 'worker')}>
          <TextInput label="Authorized worker UUID" value={workers[order.id] ?? ''} disabled={command.busy}
            onChange={e => setWorkers(previous => ({ ...previous, [order.id]: e.target.value }))} required />
          <Button type="submit" disabled={command.busy}>Assign worker</Button>
        </form>}
        {!['submitted', 'reviewed'].includes(order.status) && <form className="stack-sm" onSubmit={e => void assign(e, order.id, 'reviewer')}>
          <TextInput label="Authorized expert UUID" value={reviewers[order.id] ?? ''} disabled={command.busy}
            onChange={e => setReviewers(previous => ({ ...previous, [order.id]: e.target.value }))} required />
          <Button type="submit" disabled={command.busy}>Assign reviewer</Button>
        </form>}
      </article>)}
    <p className="muted">A user directory and order activity feed are unavailable. Use only IDs obtained through an authorized channel.</p>
    <SessionInspection />
  </>
}

function ReportView({ id }: { id: string }) {
  const { token, key } = useLiveContext()
  const command = useLiveCommand()
  const report = useQuery({ queryKey: [...key, 'report', id],
    queryFn: ({ signal }) => apiGet('/reports/{report_id}', { token, params: { report_id: id }, signal, timeoutMs: 90000 }) })
  const sessionId = report.data?.session_id
  const session = useQuery({ queryKey: [...key, 'session', sessionId], enabled: !!sessionId,
    queryFn: ({ signal }) => apiGet('/sessions/{session_id}', { token, params: { session_id: sessionId! }, signal, timeoutMs: 90000 }) })
  const [outcome, setOutcome] = useState<Schema['Review']['outcome']>('reviewed')
  const [remarks, setRemarks] = useState('')
  const [completed, setCompleted] = useState(false)
  const [readError, setReadError] = useState('')
  const [observationId, setObservationId] = useState('')
  const [evidenceId, setEvidenceId] = useState('')
  async function review(e: FormEvent) {
    e.preventDefault()
    if (!report.data || !session.data || !remarks.trim()) return
    const body: Schema['Review'] = { expected_revision: report.data.version,
      expected_session_revision: session.data.revision, outcome,
      remarks: [{ text: remarks, observation_ids: observationId ? [observationId] : [],
        evidence_ids: evidenceId ? [evidenceId] : [] }] }
    const result = await command.run(JSON.stringify(body), key => apiPost('/reports/{report_id}/review', body,
      { token, params: { report_id: id }, idempotencyKey: key, timeoutMs: 45000 }))
    if (result) { setCompleted(true); setRemarks('') }
  }
  async function getFile(evidence?: string, pdf = false) {
    setReadError('')
    try {
      const blob = evidence && sessionId
        ? await apiDownload('/sessions/{session_id}/evidence/{evidence_id}/original',
          { token, params: { session_id: sessionId, evidence_id: evidence }, timeoutMs: 45000 })
        : pdf ? await apiDownload('/reports/{report_id}/pdf', { token, params: { report_id: id }, timeoutMs: 45000 })
        : await apiDownload('/reports/{report_id}/html', { token, params: { report_id: id }, timeoutMs: 45000 })
      downloadFile(blob, evidence ? 'evidence' : pdf ? 'dossier.pdf' : 'dossier.html')
    } catch { setReadError('The authorized download could not be completed.') }
  }
  if (report.isPending) return <Skeleton />
  if (report.isError) return <ErrorState message={describeError(report.error)} onRetry={() => void report.refetch()} />
  const r = report.data
  const historical = new Set(r.observations.map(o => o.supersedes_id).filter(Boolean))
  return <>
    <PageHeading context={'Dossier / Version ' + r.version} title="Review workspace" description={r.status + ' · ' + r.id} />
    {command.error && <ErrorState message={command.error} />}
    {readError && <ErrorState message={readError} />}
    <section className="panel stack-sm"><h2>Observations</h2>
      {r.observations.map(o => <p key={o.id}>{o.field_key} · {String(o.normalized_value ?? o.raw_value ?? '—')} {o.unit ?? ''} · {historical.has(o.id) ? 'Historical' : o.status}
        {o.supersedes_id ? ' · Supersedes ' + o.supersedes_id : ''}</p>)}
      {r.unresolved.map((x, i) => <p key={i}>{x}</p>)}
    </section>
    <section className="panel stack-sm"><h2>Original sources</h2>
      {r.evidence.map(e => <div key={e.id}><span>{e.modality} · {e.id}</span>
        <Button variant="secondary" onClick={() => void getFile(e.id)}>Download original</Button></div>)}
      <Button variant="secondary" onClick={() => void getFile(undefined, true)}>Download PDF</Button>
      <Button variant="secondary" onClick={() => void getFile()}>Download HTML</Button>
    </section>
    {r.review ? <p>Review outcome · {r.review.outcome}</p> : completed ? <p role="status">Review recorded.</p>
      : session.isPending ? <Skeleton /> : session.isError ? <ErrorState message={describeError(session.error)} onRetry={() => void session.refetch()} />
      : <form className="panel stack" onSubmit={e => void review(e)}>
        <h2>Record expert review</h2>
        <Select label="Outcome" value={outcome} onChange={e => setOutcome(e.target.value as typeof outcome)}>
          <option value="reviewed">Reviewed</option><option value="rework_requested">Request rework</option>
          <option value="escalated">Escalate</option>
        </Select>
        <TextArea label="Review remarks" value={remarks} onChange={e => setRemarks(e.target.value)} required />
        <Select label="Referenced observation (optional)" value={observationId} onChange={e => setObservationId(e.target.value)}>
          <option value="">No observation reference</option>
          {r.observations.map(o => <option key={o.id} value={o.id}>{o.field_key} · revision {o.revision}{historical.has(o.id) ? ' · historical' : ''}</option>)}
        </Select>
        <Select label="Referenced evidence (optional)" value={evidenceId} onChange={e => setEvidenceId(e.target.value)}>
          <option value="">No evidence reference</option>
          {r.evidence.map(e => <option key={e.id} value={e.id}>{e.modality} · {e.id}</option>)}
        </Select>
        <Button type="submit" disabled={command.busy}>Save review</Button>
        <p className="muted">A review records remarks and does not constitute professional certification.</p>
      </form>}
  </>
}

function Queue() {
  const { token, key } = useLiveContext()
  const queue = useQuery({ queryKey: [...key, 'review-queue'],
    queryFn: ({ signal }) => apiGet('/reviews/queue', { token, signal, timeoutMs: 90000 }) })
  return <>
    <PageHeading context="Expert / Review" title="Review queue" description="Assigned dossiers awaiting review." />
    {queue.isPending ? <Skeleton /> : queue.isError ? <ErrorState message={describeError(queue.error)} onRetry={() => void queue.refetch()} />
      : !queue.data.length ? <EmptyState title="No pending reviews">Assigned submissions will appear here.</EmptyState>
      : queue.data.map(r => <article className="panel stack-sm" key={r.id}>
        <h2>{r.template.name} · Version {r.version}</h2><p>{r.id}</p>
        <Link className="button primary" to={'/manage/expert/report/' + r.id}>Review dossier</Link>
      </article>)}
  </>
}

function Admin({ view }: { view: string }) {
  const { token, key, profile } = useLiveContext()
  const [reportId, setReportId] = useState('')
  const [auditId, setAuditId] = useState('')
  const templates = useQuery({ queryKey: [...key, 'templates'], enabled: !view,
    queryFn: ({ signal }) => apiGet('/templates', { token, signal, timeoutMs: 90000 }) })
  const providers = useQuery({ queryKey: [...key, 'providers'], enabled: view === '/providers',
    queryFn: ({ signal }) => apiGet('/provider-diagnostics', { token, signal, timeoutMs: 90000 }) })
  const audit = useQuery({ queryKey: [...key, 'audit', auditId], enabled: !!auditId && view === '/audit',
    queryFn: ({ signal }) => apiGet('/reports/{report_id}/audit', { token, params: { report_id: auditId }, signal, timeoutMs: 90000 }) })
  if (view === '/providers') return <>
    <PageHeading context="Administrator" title="Provider health" description="Read-only routing diagnostics." />
    {providers.isPending ? <Skeleton /> : providers.isError ? <ErrorState message={describeError(providers.error)} onRetry={() => void providers.refetch()} />
      : <pre className="panel overflow-auto">{JSON.stringify(providers.data, null, 2)}</pre>}
  </>
  if (view === '/audit') return <>
    <PageHeading context="Administrator" title="Audit records" description="Retrieve audit references for an authorized dossier." />
    <form className="stack-sm" onSubmit={e => { e.preventDefault(); if (uuid.test(reportId.trim())) setAuditId(reportId.trim()) }}>
      <TextInput label="Dossier UUID" value={reportId} onChange={e => setReportId(e.target.value)} required pattern={uuid.source.slice(1, -1)} />
      <Button type="submit">Load audit</Button>
    </form>
    {auditId && (audit.isPending ? <Skeleton /> : audit.isError ? <ErrorState message={describeError(audit.error)} onRetry={() => void audit.refetch()} />
      : <pre className="panel overflow-auto">{JSON.stringify(audit.data, null, 2)}</pre>)}
    <p className="muted">A system-wide audit listing is unavailable.</p>
  </>
  if (view) return <ErrorState message="This workspace view is unavailable." />
  return <>
    <PageHeading context="Administrator" title="Task templates" description="Read-only task fields and validation rules." />
    <p>Current account · {profile.display_name ?? profile.id} · {profile.role}</p>
    {templates.isPending ? <Skeleton /> : templates.isError ? <ErrorState message={describeError(templates.error)} onRetry={() => void templates.refetch()} />
      : templates.data.map(t => <article className="panel stack-sm" key={t.id}>
        <h2>{t.name} · v{t.version}</h2><p>{t.simulated ? 'Synthetic template' : 'Registered template'}</p>
        <h3>Fields and evidence requirements</h3><pre className="overflow-auto">{JSON.stringify(t.fields, null, 2)}</pre>
        <h3>Validation rules</h3><pre className="overflow-auto">{JSON.stringify(t.rules, null, 2)}</pre>
      </article>)}
    <p className="muted">A general user directory and configuration editing are unavailable.</p>
  </>
}

export function LiveManagement({ role, view }: { role: ManagementRole; view: string }) {
  if (role === 'supervisor') return view ? <ErrorState message="View unavailable." /> : <Orders />
  if (role === 'admin') return <Admin view={view} />
  const match = /^\/report\/([0-9a-f-]+)$/i.exec(view)
  return match ? <ReportView id={match[1]!} /> : view ? <ErrorState message="View unavailable." /> : <Queue />
}
