import { Link, useParams } from 'react-router-dom'
import { EmptyState, StatusBadge } from '../../components/feedback'
import { PageHeading } from '../../layouts/Layouts'
import { useWorker } from '../worker/WorkerProvider'
import { profiles, roles, roleLabel, dossiersFor } from './domain'
import { ActionLink, PagedTable } from './ManagementComponents'

const base = '/manage/admin'
export function Templates() {
  const { tasks } = useWorker()
  const templates = [...new Map(tasks.map((t) => [t.template.id, t.template])).values()]
  return <><PageHeading context="Administrator / Templates" title="Task templates" description="Inspect available synthetic task definitions." />
    <PagedTable caption="Task templates" rows={templates} rowKey={(t) => t.id} columns={[
      { heading: 'Template', cell: (t) => t.name }, { heading: 'Version', cell: (t) => 'v' + t.version },
      { heading: 'Type', cell: (t) => t.simulated ? 'Synthetic' : 'Template' },
      { heading: 'Action', cell: (t) => <Link className="button secondary" to={base + '/templates/' + t.id}>View details</Link> },
    ]} /></>
}
export function TemplateDetail() {
  const { id } = useParams()
  const { tasks } = useWorker()
  const task = tasks.find((t) => t.template.id === id)
  if (!task) return <EmptyState title="Template unavailable">Choose an existing template.</EmptyState>
  const t = task.template
  return <><PageHeading context="Administrator / Templates" title={t.name} description={'Version ' + t.version + ' · Read-only synthetic definition'} />
    <section className="panel stack-sm"><h2>Checklist configuration</h2>
      {t.fields.map((f, i) => <div className="management-record" key={i}><strong>{String(f.key ?? 'Field')}</strong>
        <span className="muted">{String(f.kind ?? 'Unspecified type')} · {f.required ? 'Required' : 'Optional'}{f.unit ? ' · ' + String(f.unit) : ''}</span></div>)}
    </section>
    <section className="panel stack-sm"><h2>Required evidence</h2>
      <p>Checklist fields marked required in this synthetic template.</p>
      <ul>{t.fields.filter((f) => f.required).map((f, i) => <li key={i}>{String(f.key)}</li>)}</ul>
      <p className="muted">Modality requirements are not defined in this fixture.</p></section>
    <section className="panel stack-sm"><h2>Validation rules</h2>
      {t.rules.length ? t.rules.map((r, i) => <pre key={i}>{JSON.stringify(r, null, 2)}</pre>)
        : <p className="muted">No validation rules are supplied by this synthetic template.</p>}
      <p className="muted">Configuration changes require a supported backend write capability.</p></section>
    <div><ActionLink secondary to={base}>Back to templates</ActionLink></div></>
}
export function RolesView() {
  return <><PageHeading context="Administrator / Roles" title="Roles and users" description="Read-only synthetic profiles for the local workspace." />
    <PagedTable caption="Synthetic profiles" rows={roles.map((r) => profiles[r])} rowKey={(p) => p.id} columns={[
      { heading: 'Profile', cell: (p) => p.display_name ?? 'Unnamed' }, { heading: 'Role', cell: (p) => roleLabel[p.role] },
    ]} /><p className="muted">A live user directory and role editing are unavailable in this preview.</p></>
}
export function ProvidersView() {
  return <><PageHeading context="Administrator / Diagnostics" title="Provider health" description="Read-only local policy preview. No provider requests are made." />
    <section className="panel stack-sm"><h2>Execution policy</h2><p>AI mode · Mock</p><p>Paid execution · Disabled</p>
      <p>Live inference · Disabled</p></section>
    <PagedTable caption="Synthetic provider policy" rows={['Groq', 'Gemini', 'OpenAI', 'Sarvam', 'FreeModel']} rowKey={(p) => p} columns={[
      { heading: 'Provider', cell: (p) => p }, { heading: 'Preview status', cell: () => <StatusBadge status="unconfirmed">Not connected</StatusBadge> },
    ]} /><p className="muted">Live health requires the authorized backend diagnostics endpoint.</p></>
}
export function AuditView() {
  const { tasks } = useWorker()
  const rows = tasks.flatMap((t) => (t.reviewHistory ?? (t.review ? [t.review] : [])).map((r) => ({ task: t, review: r })))
  return <><PageHeading context="Administrator / Audit" title="Audit visibility" description="Local review records for synthetic dossiers." />
    <PagedTable caption="Local review records" rows={rows} rowKey={(r) => r.review.id} columns={[
      { heading: 'Order', cell: (r) => r.task.label }, { heading: 'Dossier', cell: (r) =>
        'v' + (dossiersFor(r.task).find((d) => d.report.id === r.review.report_id)?.report.version ?? 'unknown') },
      { heading: 'Outcome', cell: (r) => r.review.outcome.replaceAll('_', ' ') },
      { heading: 'Date', cell: (r) => new Date(r.review.created_at).toLocaleDateString() },
      { heading: 'Action', cell: (r) => <Link to={base + '/audit/' + r.review.report_id}>Inspect references</Link> },
    ]} /><p className="muted">This view contains local review records only. A system-wide audit feed is unavailable.</p></>
}
export function AuditDetail() {
  const { id } = useParams()
  const { tasks } = useWorker()
  const task = tasks.find((t) => dossiersFor(t).some((d) => d.report.id === id))
  const dossier = task && dossiersFor(task).find((d) => d.report.id === id)
  if (!task || !dossier) return <EmptyState title="Audit reference unavailable">Choose an existing local dossier.</EmptyState>
  const reviews = (task.reviewHistory ?? (task.review ? [task.review] : [])).filter((r) => r.report_id === id)
  return <><PageHeading context="Administrator / Audit" title="Dossier audit references"
    description={task.label + ' · Version ' + dossier.report.version + ' · Read-only local review records'} />
    {reviews.length ? reviews.map((r) => <section className="panel stack-sm" key={r.id}>
      <h2>Review recorded</h2><p>Outcome · {r.outcome.replaceAll('_', ' ')}</p>
      <p>Session revision · {r.session_revision}</p><p>Recorded · {new Date(r.created_at).toLocaleString()}</p>
      <p className="muted">Review reference · {r.id}</p>
    </section>) : <EmptyState title="No local review references">No review has been recorded for this version.</EmptyState>}
    <div><ActionLink secondary to={base + '/audit'}>Back to audit visibility</ActionLink></div></>
}
