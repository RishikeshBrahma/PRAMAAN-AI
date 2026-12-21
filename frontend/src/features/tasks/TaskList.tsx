import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { WorkerShell, PageHeading } from '../../layouts/Layouts'
import { Button } from '../../components/controls'
import { EmptyState, ErrorState, Progress, Skeleton, StatusBadge } from '../../components/feedback'
import { TabGroup } from '../../components/Tabs'
import { demoTasks, type DemoTask } from './fixtures'
import { useDemoAuth } from '../auth/DemoAuth'

function TaskCard({
  task,
  selected,
  onSelect,
}: {
  task: DemoTask
  selected: boolean
  onSelect: () => void
}) {
  const submitted = task.order.status === 'submitted'
  return (
    <button
      type="button"
      className="panel task-card stack"
      aria-pressed={selected}
      onClick={onSelect}
    >
      <span className="eyebrow">
        {task.label} · {task.order.site}
      </span>
      <strong className="text-xl">{task.template.name}</strong>
      <StatusBadge status={submitted ? 'confirmed' : 'processing'}>
        {submitted ? 'Submitted' : 'In progress'}
      </StatusBadge>
      <Progress value={task.session.completed} total={task.session.required} />
    </button>
  )
}

export function TaskList() {
  const { signOut } = useDemoAuth()
  const navigate = useNavigate()
  const [selected, setSelected] = useState(demoTasks[0]?.order.id)
  const [tab, setTab] = useState('active')
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['demo-tasks'],
    queryFn: async () => demoTasks,
  })
  const renderTasks = (submitted: boolean) => {
    const rows = (data ?? []).filter((t) => (t.order.status === 'submitted') === submitted)
    if (isPending) return <Skeleton />
    if (isError)
      return <ErrorState message="Tasks could not be loaded." onRetry={() => void refetch()} />
    if (!rows.length)
      return <EmptyState title="No tasks">New assignments will appear here.</EmptyState>
    return (
      <div className="stack">
        {rows.map((task) => (
          <TaskCard
            key={task.order.id}
            task={task}
            selected={
              (rows.find((t) => t.order.id === selected) ?? rows[0])?.order.id === task.order.id
            }
            onSelect={() => setSelected(task.order.id)}
          />
        ))}
      </div>
    )
  }
  const rows = (data ?? []).filter(
    (t) => (t.order.status === 'submitted') === (tab === 'submitted'),
  )
  const current = rows.find((t) => t.order.id === selected) ?? rows[0]
  const actions =
    current && !isError && !isPending ? (
      <Button onClick={() => navigate('/tasks/' + current.order.id)}>
        {tab === 'submitted' ? 'View submission' : 'Resume task'}
      </Button>
    ) : undefined
  return (
    <WorkerShell actions={actions}>
      <PageHeading
        context="Worker / Assignments"
        title="Your tasks"
        description="Select an assigned task to continue."
      />
      <TabGroup
        defaultValue="active"
        onValueChange={setTab}
        items={[
          { value: 'active', label: 'Active', content: renderTasks(false) },
          { value: 'submitted', label: 'Submitted', content: renderTasks(true) },
        ]}
      />
      <p className="eyebrow">Synthetic example · Local preview</p>
      <button
        type="button"
        className="text-button"
        onClick={() => {
          signOut()
          navigate('/')
        }}
      >
        Sign out
      </button>
    </WorkerShell>
  )
}

export function TaskPreview({ id }: { id?: string }) {
  const task = demoTasks.find((t) => t.order.id === id)
  return (
    <WorkerShell>
      <PageHeading
        context="Worker / Assignments"
        title="Task details"
        description="Local task preview."
      />
      {task ? (
        <section className="panel stack">
          <h2>{task.template.name}</h2>
          <p>
            {task.label} · {task.order.site}
          </p>
          <Progress value={task.session.completed} total={task.session.required} />
        </section>
      ) : (
        <EmptyState title="Task unavailable">This task is not in the local preview.</EmptyState>
      )}
      <Link className="button secondary" to="/tasks">
        Back to tasks
      </Link>
    </WorkerShell>
  )
}
