import { useState, type FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button, Select, TextArea } from '../../components/controls'
import { EmptyState, Notice, StatusBadge } from '../../components/feedback'
import { PageHeading } from '../../layouts/Layouts'
import { useDemoAuth } from '../auth/DemoAuth'
import { fieldLabels, MockFailure, type DossierSnapshot, type FieldKey, type Observation, type ReviewResult, type WorkerTask } from '../worker/fixtures'
import { useWorker } from '../worker/WorkerProvider'
import { displayValue } from '../worker/WorkerComponents'
import { dossiersFor, profiles } from './domain'
import { ActionLink, PagedTable, TaskIssues } from './ManagementComponents'

const expert = '/manage/expert'
type Entry = { task: WorkerTask; dossier: DossierSnapshot }
function entries(tasks: WorkerTask[]): Entry[] {
  return tasks.flatMap((task) => dossiersFor(task).map((dossier) => ({ task, dossier })))
}
export function ReviewQueue({ all = false }: { all?: boolean }) {
  const { tasks } = useWorker()
  const [search, setSearch] = useState('')
  const rows = entries(tasks).filter(({ task, dossier }) => task.order.reviewer_id === profiles.expert.id && (all || task.report?.id === dossier.report.id &&
    task.session?.status === 'submitted') && (task.label + ' ' + task.order.site).toLowerCase().includes(search.toLowerCase().trim()))
  return <>
    <PageHeading context={'Expert / ' + (all ? 'Dossiers' : 'Review queue')} title={all ? 'Dossiers' : 'Review queue'}
      description={all ? 'Inspect submitted versions and their recorded outcomes.' : 'Review the latest submissions awaiting a decision.'} />
    <label className="management-search">Search orders or sites<input className="control" value={search} onChange={(e) => setSearch(e.target.value)} /></label>
    <PagedTable caption={all ? 'Dossier versions' : 'Pending reviews'} rows={rows} rowKey={(e) => e.dossier.report.id} columns={[
      { heading: 'Order', cell: (e) => e.task.label }, { heading: 'Site', cell: (e) => e.task.order.site },
      { heading: 'Version', cell: (e) => 'v' + e.dossier.report.version },
      { heading: 'Status', cell: (e) => e.task.reviewHistory?.find((r) => r.report_id === e.dossier.report.id)?.outcome.replaceAll('_', ' ')
        ?? (e.task.review?.report_id === e.dossier.report.id ? e.task.review.outcome.replaceAll('_', ' ') : 'Awaiting review') },
      { heading: 'Action', cell: (e) => <Link className="button secondary" to={expert + '/dossiers/' + e.dossier.report.id}>Open dossier</Link> },
    ]} />
  </>
}
export function ReviewHistory() {
  const { tasks } = useWorker()
  const rows = tasks.flatMap((task) => (task.reviewHistory ?? (task.review ? [task.review] : [])).map((review) => ({ task, review })))
  return <><PageHeading context="Expert / History" title="Review history" description="Decisions remain linked to their submitted dossier versions." />
    <PagedTable caption="Review history" rows={rows} rowKey={(e) => e.review.id} columns={[
      { heading: 'Order', cell: (e) => e.task.label }, { heading: 'Outcome', cell: (e) => e.review.outcome.replaceAll('_', ' ') },
      { heading: 'Date', cell: (e) => new Date(e.review.created_at).toLocaleDateString() },
      { heading: 'Action', cell: (e) => <Link to={expert + '/dossiers/' + e.review.report_id}>View reviewed version</Link> },
    ]} /></>
}
function canonical(d: DossierSnapshot) {
  const ids = new Set(d.intelligence ? Object.values(d.intelligence.canonical) : d.checklist.flatMap((r) => r.observationIds))
  return d.observations.filter((o) => ids.has(o.id))
}
function sourceLabel(d: DossierSnapshot, o: Observation) {
  return o.sources.map((s) => d.evidence.find((e) => e.dto.id === s.evidence_id)?.label ?? s.modality + ' · Source unavailable').join(', ')
}
function label(field: string) { return fieldLabels[field as FieldKey] ?? field }
function exportHtml(task: WorkerTask, d: DossierSnapshot) {
  const escape = (s: string) => s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!)
  const rows = canonical(d).map((o) => '<tr><td>' + escape(label(o.field_key)) + '</td><td>' + escape(displayValue(o)) +
    '</td><td>' + escape(sourceLabel(d, o)) + '</td></tr>').join('')
  const html = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Synthetic dossier</title><h1>' +
    escape(task.label + ' · Dossier v' + d.report.version) + '</h1><p>Synthetic local preview. Review does not constitute certification.</p>' +
    '<table><thead><tr><th>Field</th><th>Value</th><th>Source</th></tr></thead><tbody>' + rows + '</tbody></table></html>'
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html' }))
  const a = document.createElement('a'); a.href = url; a.download = task.label + '-v' + d.report.version + '.html'; a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
function ReviewForm({ task, dossier }: { task: WorkerTask; dossier: DossierSnapshot }) {
  const { store } = useWorker()
  const { profile } = useDemoAuth()
  const [outcome, setOutcome] = useState<ReviewResult['outcome']>('reviewed')
  const [text, setText] = useState('')
  const [field, setField] = useState<FieldKey>('document_reference')
  const [reference, setReference] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  function submit(e: FormEvent) {
    e.preventDefault()
    try {
      store.reviewDossier(task.order.id, profile!.role, { reportId: dossier.report.id, expectedVersion: dossier.report.version,
        expectedSessionRevision: dossier.sessionRevision, outcome, text, observationIds: reference ? [reference] : [],
        ...(outcome === 'rework_requested' ? { reworkField: field } : {}) })
      setSaved(true); setError('')
    } catch (err) { setError(err instanceof MockFailure ? err.message : 'Review could not be saved.') }
  }
  if (saved) return <Notice>Review recorded for dossier version {dossier.report.version}.</Notice>
  return <form className="panel management-form stack" onSubmit={submit}>
    <h2>Record review</h2><p className="muted">Decision applies to version {dossier.report.version}, session revision {dossier.sessionRevision}.</p>
    <Select label="Review outcome" value={outcome} onChange={(e) => setOutcome(e.target.value as ReviewResult['outcome'])}>
      <option value="reviewed">Review complete</option><option value="rework_requested">Request rework</option><option value="escalated">Escalate</option>
    </Select>
    {outcome === 'rework_requested' && <Select label="Field to recapture" value={field} onChange={(e) => setField(e.target.value as FieldKey)}>
      {Object.entries(fieldLabels).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
    </Select>}
    <Select label="Referenced observation" value={reference} onChange={(e) => setReference(e.target.value)}>
      <option value="">General remarks</option>{canonical(dossier).map((o) =>
        <option key={o.id} value={o.id}>{label(o.field_key)} · {displayValue(o)} · r{o.revision}</option>)}
    </Select>
    <TextArea label="Review remarks" value={text} onChange={(e) => setText(e.target.value)} required />
    {error && <Notice error>{error}</Notice>}<div><Button type="submit">Save review</Button></div>
  </form>
}
export function DossierDetail({ editable = false }: { editable?: boolean }) {
  const { id } = useParams()
  const { tasks } = useWorker()
  const entry = entries(tasks).find((e) => e.dossier.report.id === id)
  if (!entry || editable && entry.task.order.reviewer_id !== profiles.expert.id)
    return <EmptyState title="Dossier unavailable">Return to the dossier list and choose an authorized submitted version.</EmptyState>
  const { task, dossier: d } = entry
  const current = task.report?.id === d.report.id && task.session?.status === 'submitted' && task.session.revision === d.sessionRevision
  const observations = canonical(d)
  const history = d.observations.filter((o) => !observations.some((c) => c.id === o.id))
  const reviews = (task.reviewHistory ?? (task.review ? [task.review] : [])).filter((r) => r.report_id === d.report.id)
  const base = editable ? expert : '/manage/supervisor'
  return <>
    <PageHeading context={task.label + ' · ' + task.order.site} title={'Dossier version ' + d.report.version}
      description={'Session revision ' + d.sessionRevision + ' · ' + (current ? 'Awaiting review' : 'Recorded submission')} />
    <div className="management-actions"><Button variant="secondary" onClick={() => exportHtml(task, d)}>Export synthetic HTML</Button>
      <Button variant="secondary" disabled>PDF export requires backend</Button></div>
    <div className="management-split">
      <div className="stack"><section className="panel stack-sm"><h2>Canonical observations</h2>
        {observations.map((o) => <div className="management-record" key={o.id}><strong>{label(o.field_key)}</strong>
          <span>{displayValue(o)} · revision {o.revision}</span><StatusBadge status={o.status === 'confirmed' ? 'confirmed' : 'attention'}>{o.status}</StatusBadge>
          {o.source_quality?.includes('low_confidence') && <StatusBadge status="attention">Low confidence</StatusBadge>}
          {d.intelligence?.confidence[o.field_key] && <span className="muted">
            Confidence · {d.intelligence.confidence[o.field_key]!.level}</span>}
          {o.sources.map((s) => d.evidence.some((e) => e.dto.id === s.evidence_id)
            ? <a className="text-button" key={s.evidence_id} href={'#source-' + s.evidence_id}>
              {d.evidence.find((e) => e.dto.id === s.evidence_id)!.label}</a>
            : <span className="muted" key={s.evidence_id}>Source unavailable</span>)}</div>)}
      </section><section className="panel stack-sm"><h2>Evidence links</h2><p className="muted">Source to observation relationships</p>
        {d.intelligence ? d.intelligence.graph.edges.map((edge, i) => <div className="evidence-link" key={i}>
          <span>{String(edge.source ?? 'Unknown')}</span><span aria-label="to">→</span>
          <span>{String(edge.target ?? 'Unknown')} · {String(edge.kind ?? 'link')}</span></div>)
          : observations.map((o) => <div className="evidence-link" key={o.id}><span>{sourceLabel(d, o)}</span>
            <span aria-label="supports">→</span><strong>{label(o.field_key)} · r{o.revision}</strong></div>)}</section>
        <section className="panel stack-sm"><h2>Calculation results</h2>
          {d.intelligence?.rules.length ? d.intelligence.rules.map((rule) => <div className="management-record" key={rule.rule_id}>
            <strong>{rule.rule_id} · v{rule.version}</strong><span>Outcome · {rule.outcome}</span>
            <span>Inputs · {rule.inputs.join(', ') || 'None recorded'}</span>
            <span>Result · {rule.value == null ? 'Not recorded' : JSON.stringify(rule.value)}</span><p>{rule.reason}</p>
          </div>) : <p className="muted">No calculation results are recorded in this synthetic fixture.</p>}</section>
      </div>
      <div className="stack"><section className="panel stack-sm"><h2>Source preview</h2>
        {d.evidence.map((e) => <div className="management-record" id={'source-' + e.dto.id} key={e.dto.id}><strong>{e.label}</strong>
          <span className="muted">{e.dto.modality} · {e.dto.status}</span>
          {e.transcript ? <p>{e.transcript}</p> : <p className="muted">Original file preview unavailable in this local simulation.</p>}</div>)}
      </section>
      <section className="panel stack-sm"><h2>Submission completeness</h2>
        {d.checklist.map((r) => <div className="check-row" key={r.key}><span>{r.label}</span>
          <StatusBadge status={r.state === 'confirmed' ? 'confirmed' : 'attention'}>{r.state}</StatusBadge></div>)}
        {d.intelligence?.issues.map((issue, i) => <p className="muted" key={i}>{String(issue.field_key ?? 'Field')} · {String(issue.code ?? 'Issue')}</p>)}
        {d.report.unresolved.map((issue, i) => <p key={i}>Unresolved · {issue}</p>)}
      </section>
      </div>
    </div>
    <section className="panel stack-sm"><h2>Historical observations</h2>
      {history.length ? history.map((o) => <div className="management-record" key={o.id}>
        <strong>{label(o.field_key)} · {displayValue(o)}</strong><span className="muted">Historical · revision {o.revision} · {sourceLabel(d, o)}</span>
      </div>) : <p className="muted">No superseded observations in this version.</p>}
    </section>
    <section className="panel stack-sm"><h2>Version comparison</h2>
      {dossiersFor(task).filter((v) => v.report.id !== d.report.id).map((v) => <div key={v.report.id} className="management-record">
        <Link to={base + '/dossiers/' + v.report.id}>Compare version {v.report.version}</Link>
        {canonical(v).map((o) => <span key={o.id}>{label(o.field_key)} · {displayValue(o)} · r{o.revision}</span>)}
      </div>)}
      {dossiersFor(task).length < 2 && <p className="muted">No other submitted versions.</p>}
    </section>
    <section className="panel stack-sm"><h2>Review history</h2>
      {reviews.length ? reviews.map((r) => <div className="management-record" key={r.id}>
        <strong>{r.outcome.replaceAll('_', ' ')} · session revision {r.session_revision}</strong>
        {r.remarks.map((m, i) => <p key={i}>{m.text} {m.observation_ids.length ? '· Observation references: ' + m.observation_ids.join(', ') : ''}</p>)}
      </div>) : <p className="muted">No review recorded for this version.</p>}
    </section>
    {editable && current && <ReviewForm key={d.report.id} task={task} dossier={d} />}
    {editable && !current && <Notice>This version is read-only. Decisions require the current unreviewed submission.</Notice>}
    <p className="muted">Review records remarks and workflow status. It does not constitute professional certification.</p>
    <div><ActionLink secondary to={editable ? expert + '/dossiers' : base + '/orders'}>Back to {editable ? 'dossiers' : 'work orders'}</ActionLink></div>
    {!editable && <TaskIssues task={task} />}
  </>
}
