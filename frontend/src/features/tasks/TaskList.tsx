import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { WorkerShell, PageHeading } from '../../layouts/Layouts'
import { Button, Select } from '../../components/controls'
import { EmptyState, ErrorState, Progress, Skeleton, StatusBadge } from '../../components/feedback'
import { TabGroup } from '../../components/Tabs'
import { useDemoAuth } from '../auth/DemoAuth'
import { useWorker } from '../worker/WorkerProvider'
import { MockFailure, type Scenario, type WorkerTask } from '../worker/fixtures'
import { WorkerError } from '../worker/WorkerComponents'
import { RoleSwitcher } from '../auth/RoleSwitcher'
import { demoProfile } from './fixtures'

function TaskCard({ task, selected, onSelect }: { task: WorkerTask; selected: boolean; onSelect: () => void }) {
  const submitted = ['submitted', 'reviewed', 'escalated'].includes(task.order.status)
  return <button type="button" className="panel task-card stack" aria-pressed={selected} onClick={onSelect}>
    <span className="eyebrow">{task.label} · {task.order.site}</span>
    <strong className="text-xl">{task.template.name}</strong>
    <StatusBadge status={submitted ? 'confirmed' : 'processing'}>
      {task.review?.outcome === 'rework_requested' ? 'Rework requested' : submitted ? 'Submitted' : task.session ? 'In progress' : 'Assigned'}
    </StatusBadge>
    <Progress value={task.session?.completed ?? 0} total={task.session?.required ?? task.checklist.length} />
  </button>
}

export function TaskList() {
  const { signOut } = useDemoAuth()
  const { tasks, store, scenario, setScenario, execute, busy, taskRoot, scope } = useWorker()
  const navigate = useNavigate()
  const [selected, setSelected] = useState(tasks[0]?.order.id)
  const [tab, setTab] = useState('active')
  const query = useQuery({ queryKey: ['worker-tasks', scope, scenario], queryFn: () => store.list(scenario) })
  const rows = tasks.filter((t) => t.order.worker_id === demoProfile.id && query.data?.includes(t.order.id))
  const isSubmitted = (t: WorkerTask) => ['submitted', 'reviewed', 'escalated'].includes(t.order.status)
  const filtered = rows.filter((t) => isSubmitted(t) === (tab === 'submitted'))
  const current = filtered.find((t) => t.order.id === selected) ?? filtered[0]
  async function openTask() {
    if (!current) return
    if (tab === 'submitted') { navigate(taskRoot + '/' + current.order.id); return }
    if (!current.session && !await execute(current.order.id, { type: 'start', expected: current.order.revision })) return
    navigate(taskRoot + '/' + current.order.id + '/work')
  }
  function render(submitted: boolean) {
    if (query.isPending) return <Skeleton label="Loading assignments" />
    if (query.isError) return <ErrorState message={query.error instanceof MockFailure ? query.error.message : 'Tasks could not be loaded.'}
      onRetry={() => { setScenario('normal'); void query.refetch() }} />
    const list = rows.filter((t) => isSubmitted(t) === submitted)
    if (!list.length) return <EmptyState title="No tasks">New assignments will appear here.</EmptyState>
    return <div className="stack">{list.map((task) => <TaskCard key={task.order.id} task={task}
      selected={current?.order.id === task.order.id} onSelect={() => setSelected(task.order.id)} />)}</div>
  }
  const actions = current && !query.isPending && !query.isError ? <>
    {tab === 'active' && <Link className="button secondary" to={taskRoot + '/' + current.order.id}>Task details</Link>}
    <Button disabled={busy} onClick={() => void openTask()}>
      {tab === 'submitted' ? 'View submission' : current.session ? 'Resume task' : 'Start task'}
    </Button>
  </> : undefined
  return <WorkerShell actions={actions}>
    <PageHeading context="Worker / Assignments" title="Your tasks" description="Select an assigned task to continue." />
    <WorkerError />
    <TabGroup defaultValue="active" onValueChange={setTab} items={[
      { value: 'active', label: 'Active', content: render(false) },
      { value: 'submitted', label: 'Submitted', content: render(true) },
    ]} />
    <p className="eyebrow">Synthetic example · Local preview</p>
    {scope === 'app' && <RoleSwitcher />}
    {scope === 'app' && <details className="preview-conditions">
      <summary>Preview conditions</summary>
      <Select label="Mock response" value={scenario} onChange={(e) => setScenario(e.target.value as Scenario)}>
        <option value="normal">Normal</option><option value="empty">No assignments</option>
        <option value="denied">Permission denied</option><option value="unavailable">Connection lost</option>
        <option value="stale">Next action has a stale revision</option><option value="slow">Slow loading</option>
      </Select>
    </details>}
    {scope === 'app' && <button className="text-button" onClick={() => { signOut(); navigate('/login') }}>Sign out</button>}
  </WorkerShell>
}
