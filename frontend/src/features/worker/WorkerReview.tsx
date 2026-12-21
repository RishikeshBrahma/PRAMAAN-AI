import { useNavigate } from 'react-router-dom'
import { Button, ConfirmDialog } from '../../components/controls'
import { Progress } from '../../components/feedback'
import { WorkerShell, PageHeading } from '../../layouts/Layouts'
import { useWorker } from './WorkerProvider'
import { type WorkerTask } from './fixtures'
import { currentObservation } from './mockStore'
import { ActionLink, Checklist, displayValue, Guidance, ObservationHistory, WorkerError } from './WorkerComponents'

export function WorkerReview({ task }: { task: WorkerTask }) {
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
