import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Button, Select, TextInput } from '../../components/controls'
import { EmptyState, Notice } from '../../components/feedback'
import { PageHeading } from '../../layouts/Layouts'
import { useDemoAuth } from '../auth/DemoAuth'
import { demoProfile } from '../tasks/fixtures'
import { useWorker } from '../worker/WorkerProvider'
import { MockFailure } from '../worker/fixtures'
import type { WorkerTask } from '../worker/fixtures'
import { profiles } from './domain'
import { ActionLink, managementStatus, matchesTask, PagedTable, SearchFilters, TaskIssues, TaskProgress, TaskStatus, workerName } from './ManagementComponents'

const base = '/manage/supervisor'
const statuses = ['created', 'assigned', 'in_progress', 'submitted', 'rework_requested', 'reviewed', 'escalated']
export function SupervisorOverview() {
  const { tasks } = useWorker()
  const attention = tasks.filter((t) => t.order.status === 'escalated' || t.checklist.some((r) => r.state === 'conflicting')).length
  const metrics = [
    { label: 'Active orders', value: tasks.filter((t) => ['created', 'assigned', 'in_progress', 'rework_requested'].includes(managementStatus(t))).length, filter: 'active' },
    { label: 'Needs attention', value: attention, filter: 'attention' },
    { label: 'Submitted', value: tasks.filter((t) => managementStatus(t) === 'submitted').length, filter: 'submitted' },
  ]
  return <>
    <PageHeading context="Supervisor / Overview" title="Operations overview" description="Monitor assignments and evidence progress." />
    <div className="management-metrics">{metrics.map((m) => <Link key={m.label} className="panel stack-sm metric-link"
      to={base + '/orders?status=' + m.filter}><span className="muted">{m.label}</span><strong>{m.value}</strong></Link>)}</div>
    <div className="management-section-heading"><h2>Work orders</h2><ActionLink to={base + '/orders/new'}>Create work order</ActionLink></div>
    <OrderTable />
  </>
}
function OrderTable() {
  const { tasks } = useWorker()
  const [params] = useSearchParams()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState(params.get('status') ?? 'all')
  const filtered = tasks.filter((t) => matchesTask(t, search) && (status === 'all' ||
    status === 'active' && ['created', 'assigned', 'in_progress', 'rework_requested'].includes(managementStatus(t)) ||
    status === 'attention' && (t.order.status === 'escalated' || t.checklist.some((r) => r.state === 'conflicting')) ||
    managementStatus(t) === status))
  return <>
    <SearchFilters search={search} setSearch={setSearch} status={status} setStatus={setStatus}
      options={['active', 'attention', ...statuses]} />
    <PagedTable caption="Work orders" rows={filtered} rowKey={(t) => t.order.id} columns={[
      { heading: 'Order', cell: (t) => <Link to={base + '/orders/' + t.order.id}>{t.label}</Link> },
      { heading: 'Site', cell: (t) => t.order.site },
      { heading: 'Worker', cell: (t) => workerName(t.order.worker_id) },
      { heading: 'Progress', cell: (t) => (t.session?.completed ?? 0) + ' of ' + t.checklist.length },
      { heading: 'Status', cell: (t) => <TaskStatus status={managementStatus(t)} /> },
      { heading: 'Action', cell: (t) => <Link className="button secondary" to={base + '/orders/' + t.order.id}>Open</Link> },
    ]} />
  </>
}
export function SupervisorOrders() {
  return <><PageHeading context="Supervisor / Work orders" title="Work orders" description="Search and monitor local work orders." />
    <div><ActionLink to={base + '/orders/new'}>Create work order</ActionLink></div><OrderTable /></>
}
export function CreateOrder() {
  const { store } = useWorker()
  const { profile } = useDemoAuth()
  const navigate = useNavigate()
  const [site, setSite] = useState('')
  const [priority, setPriority] = useState<NonNullable<WorkerTask['priority']>>('medium')
  const [error, setError] = useState('')
  const template = store.snapshot()[0]!.template
  function submit(e: FormEvent) {
    e.preventDefault()
    try { const id = store.createOrder(site, profile!.role, priority); navigate(base + '/orders/' + id) }
    catch (err) { setError(err instanceof MockFailure ? err.message : 'Unable to create the order.') }
  }
  return <><PageHeading context="Supervisor / Work orders" title="Create work order" description="Create a synthetic order, then assign a worker." />
    <form className="panel management-form stack" onSubmit={submit}>
      <h2>Order details</h2><TextInput label="Task template" value={template.name + ' · Synthetic v' + template.version} readOnly />
      <TextInput label="Site" value={site} maxLength={100} onChange={(e) => setSite(e.target.value)} error={error || undefined} />
      <Select label="Priority" value={priority} onChange={(e) => setPriority(e.target.value as NonNullable<WorkerTask['priority']>)}>
        <option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option>
      </Select>
      <div className="management-actions"><ActionLink secondary to={base + '/orders'}>Cancel</ActionLink>
        <Button type="submit">Create order</Button></div>
    </form></>
}
export function OrderDetail() {
  const { id } = useParams()
  const { tasks, store } = useWorker()
  const { profile } = useDemoAuth()
  const task = tasks.find((t) => t.order.id === id)
  const [worker, setWorker] = useState(demoProfile.id)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [reviewerSaved, setReviewerSaved] = useState(false)
  if (!task) return <EmptyState title="Order unavailable">Return to work orders and select an existing order.</EmptyState>
  function assign(e: FormEvent) {
    e.preventDefault()
    if (!task) return
    try { store.assignWorker(task.order.id, worker, task.order.revision, profile!.role); setSaved(true); setError('') }
    catch (err) { setError(err instanceof MockFailure ? err.message : 'Assignment failed.') }
  }
  function assignReviewer(e: FormEvent) {
    e.preventDefault()
    if (!task) return
    try { store.assignReviewer(task.order.id, profiles.expert.id, task.order.revision, profile!.role)
      setReviewerSaved(true); setError('') }
    catch (err) { setError(err instanceof MockFailure ? err.message : 'Reviewer assignment failed.') }
  }
  return <>
    <PageHeading context={'Supervisor / ' + task.label} title="Order detail" description={task.template.name + ' · ' + task.order.site} />
    {saved && <Notice>Assignment saved in the local preview.</Notice>}
    {reviewerSaved && <Notice>Reviewer assignment saved in the local preview.</Notice>}
    {error && <Notice error>{error}</Notice>}
    <div className="review-grid">
      <section className="panel stack-sm"><h2>Work order</h2><strong>{task.label}</strong><TaskStatus status={managementStatus(task)} />
        <p>Assigned worker · {workerName(task.order.worker_id)}</p>
        <p>Reviewer · {task.order.reviewer_id === profiles.expert.id ? 'Demo expert' : 'Unassigned'}</p>
        {task.priority && <p>Priority · {task.priority}</p>}
        <p className="muted">Template · {task.template.name} v{task.template.version}</p></section>
      <TaskIssues task={task} />
    </div>
    {!task.session && ['created', 'assigned'].includes(task.order.status) && <form className="panel management-form stack" onSubmit={assign}>
      <h2>Worker assignment</h2><Select label="Synthetic worker" value={worker} onChange={(e) => setWorker(e.target.value)}>
        <option value={demoProfile.id}>Demo worker</option></Select><div><Button type="submit">Save assignment</Button></div>
      <p className="muted">The worker directory is a local fixture.</p>
    </form>}
    {!task.report && !task.order.reviewer_id && <form className="panel management-form stack" onSubmit={assignReviewer}>
      <h2>Reviewer assignment</h2><p>Available synthetic reviewer · Demo expert</p>
      <div><Button type="submit">Assign expert</Button></div></form>}
    {task.report && <section className="panel stack-sm"><h2>Submitted dossiers</h2>
      {(task.dossiers ?? []).map((d) => <Link key={d.report.id} className="text-button" to={base + '/dossiers/' + d.report.id}>
        View dossier version {d.report.version}</Link>)}</section>}
    <section className="panel stack-sm"><h2>Assignment monitoring</h2><TaskProgress task={task} />
      <p className="muted">Current order revision · {task.order.revision}</p></section>
    <div><ActionLink secondary to={base + '/orders'}>Back to work orders</ActionLink></div>
  </>
}
