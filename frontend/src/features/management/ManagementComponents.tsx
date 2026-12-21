import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Button, Select, TextInput } from '../../components/controls'
import { EmptyState, Progress, StatusBadge, type Status } from '../../components/feedback'
import { demoProfile } from '../tasks/fixtures'
import type { WorkerTask } from '../worker/fixtures'

export function ActionLink({ to, children, secondary = false }: { to: string; children: ReactNode; secondary?: boolean }) {
  return <Link className={'button ' + (secondary ? 'secondary' : 'primary')} to={to}>{children}</Link>
}
export function TaskStatus({ status }: { status: string }) {
  const styles: Record<string, Status> = { assigned: 'processing', created: 'unconfirmed', in_progress: 'processing',
    submitted: 'attention', reviewed: 'confirmed', escalated: 'escalated', rework_requested: 'attention' }
  return <StatusBadge status={styles[status] ?? 'unconfirmed'}>{status.replaceAll('_', ' ')}</StatusBadge>
}
export function managementStatus(task: WorkerTask) {
  return task.session?.status === 'rework_requested' ? 'rework_requested' : task.order.status
}
export function workerName(id?: string | null) {
  return id === demoProfile.id ? 'Demo worker' : id ? 'Unrecognized worker' : 'Unassigned'
}
export function TaskProgress({ task }: { task: WorkerTask }) {
  return <Progress value={task.session?.completed ?? 0} total={task.session?.required ?? task.checklist.length} />
}
export function SearchFilters({ search, setSearch, status, setStatus, options }: {
  search: string; setSearch: (v: string) => void; status: string; setStatus: (v: string) => void; options: string[]
}) {
  return <div className="management-filters">
    <TextInput label="Search" placeholder="Order, site or worker" value={search} onChange={(e) => setSearch(e.target.value)} />
    <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
      <option value="all">All statuses</option>{options.map((s) => <option key={s} value={s}>{s.replaceAll('_', ' ')}</option>)}
    </Select>
  </div>
}
export function PagedTable<T>({ rows, columns, rowKey, caption }: {
  rows: T[]; columns: { heading: string; cell: (row: T) => ReactNode }[]; rowKey: (row: T) => string; caption: string
}) {
  const [page, setPage] = useState(0)
  const size = 8
  const last = Math.max(0, Math.ceil(rows.length / size) - 1)
  const current = Math.min(page, last)
  if (!rows.length) return <EmptyState title="No matching records">Change the filters or return after work is assigned.</EmptyState>
  return <div className="management-table-wrap">
    <table className="management-table"><caption className="sr-only">{caption}</caption>
      <thead><tr>{columns.map((c) => <th scope="col" key={c.heading}>{c.heading}</th>)}</tr></thead>
      <tbody>{rows.slice(current * size, (current + 1) * size).map((row) => <tr key={rowKey(row)}>
        {columns.map((c) => <td key={c.heading} data-label={c.heading}>{c.cell(row)}</td>)}
      </tr>)}</tbody>
    </table>
    {last > 0 && <div className="management-pagination"><Button variant="secondary" disabled={current === 0}
      onClick={() => setPage(current - 1)}>Previous</Button><span>Page {current + 1} of {last + 1}</span>
      <Button variant="secondary" disabled={current === last} onClick={() => setPage(current + 1)}>Next</Button></div>}
  </div>
}
export function matchesTask(task: WorkerTask, search: string) {
  return [task.label, task.order.site, workerName(task.order.worker_id)].join(' ').toLowerCase().includes(search.trim().toLowerCase())
}
export function TaskIssues({ task }: { task: WorkerTask }) {
  const issues = task.checklist.filter((r) => r.state !== 'confirmed')
  return <section className="panel stack-sm"><h2>Evidence completeness</h2><TaskProgress task={task} />
    {issues.length ? <ul className="worker-list">{issues.map((r) => <li className="check-row" key={r.key}>
      <span>{r.label}</span><StatusBadge status="attention">{r.state}</StatusBadge></li>)}</ul>
      : <p className="muted">All checklist items are confirmed.</p>}
    {task.session?.status === 'escalated' && <StatusBadge status="escalated">Escalated for review</StatusBadge>}
  </section>
}
