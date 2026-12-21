import { initialTasks, fieldLabels, MockFailure, type Command, type FieldKey, type FieldRow,
  type Observation, type Scenario, type Session, type WorkerTask } from './fixtures'
import { readDemoTasks, saveDemoTasks } from './demoStorage'

const uuid = () => crypto.randomUUID()
const delay = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))
function requireSession(task: WorkerTask): Session {
  if (!task.session) throw new MockFailure('invalid', 'Start the task first.')
  return task.session
}

// This is an offline stand-in for server responses. It never processes files or calls a model.
function assess(task: WorkerTask): WorkerTask {
  const session = requireSession(task)
  const conflict = task.checklist.find((r) => r.state === 'conflicting')
  const pending = task.checklist.find((r) => r.state === 'unconfirmed')
  const missing = task.checklist.find((r) => r.state === 'missing')
  const selected = conflict ?? pending ?? missing
  const next: Session['next_action'] = selected ? {
    type: conflict ? 'confirm' : pending ? 'confirm' : selected.key === 'document_reference' ? 'request_document' : 'ask',
    field_key: selected.key,
    instruction: conflict ? 'Resolve the conflicting ' + selected.label.toLowerCase() + ' values.'
      : pending ? 'Confirm the ' + selected.label.toLowerCase() + ' observation.'
      : 'Provide the ' + selected.label.toLowerCase() + '.',
    reason: 'Synthetic fixture guidance',
  } : { type: 'submit', field_key: null, instruction: 'Review the dossier before submitting.', reason: 'Synthetic fixture complete' }
  return { ...task, session: { ...session, revision: session.revision + 1,
    status: selected ? 'needs_evidence' : 'ready_for_review',
    completed: task.checklist.filter((r) => r.state === 'confirmed').length,
    next_action: next, issues: task.checklist.filter((r) => r.state !== 'confirmed').map((r) => ({
      code: r.state === 'conflicting' ? 'contradiction' : r.state, field_key: r.key,
    })) } }
}

export class MockWorkerStore {
  private tasks: WorkerTask[]
  constructor(private persistent = true) {
    this.tasks = (persistent ? readDemoTasks() : undefined) ?? initialTasks()
  }
  private listeners = new Set<() => void>()
  private staleOnce = false
  subscribe = (fn: () => void) => { this.listeners.add(fn); return () => { this.listeners.delete(fn) } }
  snapshot = () => this.tasks
  private save(task: WorkerTask) {
    this.tasks = this.tasks.map((t) => t.order.id === task.order.id ? task : t)
    if (this.persistent) saveDemoTasks(this.tasks)
    this.listeners.forEach((fn) => fn())
  }
  setScenario(scenario: Scenario) { this.staleOnce = scenario === 'stale' }
  async list(scenario: Scenario) {
    await delay(scenario === 'slow' ? 1800 : 120)
    if (scenario === 'denied') throw new MockFailure('denied', 'Your account cannot access these assignments.')
    if (scenario === 'unavailable') throw new MockFailure('unavailable', 'Tasks could not be loaded. Try again.')
    return scenario === 'empty' ? [] : this.tasks.map((t) => t.order.id)
  }
  async execute(orderId: string, cmd: Command, scenario: Scenario) {
    await delay(80)
    if (scenario === 'denied') throw new MockFailure('denied', 'Access to this task was denied.')
    if (scenario === 'unavailable') throw new MockFailure('unavailable', 'Connection unavailable. Try again.')
    const task = this.tasks.find((t) => t.order.id === orderId)
    if (!task) throw new MockFailure('denied', 'Task unavailable.')
    const revision = task.session?.revision ?? task.order.revision
    if (this.staleOnce) {
      this.staleOnce = false
      const updated = task.session ? { ...task, session: { ...task.session, revision: revision + 1 } }
        : { ...task, order: { ...task.order, revision: revision + 1 } }
      this.save(updated)
      throw new MockFailure('revision_conflict', 'The session changed. Refresh and review the latest values.')
    }
    if (revision !== cmd.expected) throw new MockFailure('revision_conflict', 'The session changed. Refresh and review the latest values.')
    if (cmd.type === 'start') {
      if (task.session) return
      const session: Session = { id: uuid(), order_id: orderId, status: 'collecting', revision: 1,
        completed: 0, required: task.checklist.length, issues: [], next_action: null }
      const started = assess({ ...task, session, order: { ...task.order, status: 'in_progress', revision: task.order.revision + 1 } })
      this.save(started)
      return
    }
    const session = requireSession(task)
    if (['submitted', 'reviewed', 'escalated'].includes(session.status))
      throw new MockFailure('blocked', 'This session is read-only.')
    if (cmd.type === 'record') {
      if (!cmd.value.trim()) throw new MockFailure('invalid', 'Enter an observed value.')
      if ((cmd.field === 'length' || cmd.field === 'width') && !/^\d+(\.\d+)?$/.test(cmd.value.trim()))
        throw new MockFailure('invalid', 'Enter a number in metres.')
      if (task.evidence.some((e) => e.fingerprint === cmd.fingerprint))
        throw new MockFailure('duplicate', 'This evidence is already attached. Review the existing source.')
      const evidenceId = uuid()
      const observationId = uuid()
      const field = task.checklist.find((r) => r.key === cmd.field)
      if (!field) throw new MockFailure('invalid', 'Unknown field.')
      const revision = Math.max(0, ...task.observations.filter((o) => o.field_key === cmd.field).map((o) => o.revision)) + 1
      const obs: Observation = { id: observationId, field_key: cmd.field, raw_value: cmd.value.trim(),
        normalized_value: null, unit: cmd.field === 'length' || cmd.field === 'width' ? 'm' : null,
        status: 'unconfirmed', revision, sources: [{ evidence_id: evidenceId, modality: cmd.kind }] }
      const evidence = { dto: { id: evidenceId, session_id: session.id, modality: cmd.kind, status: 'received' as const },
        label: cmd.label, fingerprint: cmd.fingerprint, quality: 'unchecked' as const, transcript: cmd.transcript }
      const checklist = task.checklist.map((r): FieldRow => r.key === cmd.field
        ? { ...r, state: 'unconfirmed', observationIds: [observationId] } : r)
      this.save(assess({ ...task, order: { ...task.order, status: 'in_progress' }, checklist,
        observations: [...task.observations, obs], evidence: [...task.evidence, evidence] }))
      return
    }
    if (cmd.type === 'confirm') {
      const obs = task.observations.find((o) => o.id === cmd.observationId)
      const row = task.checklist.find((r) => r.key === obs?.field_key)
      if (!obs || !row || !row.observationIds.includes(obs.id) || row.state === 'confirmed')
        throw new MockFailure('revision_conflict', 'This observation is no longer current. Refresh the task.')
      const latest = Math.max(...task.observations.filter((o) => o.field_key === obs.field_key).map((o) => o.revision))
      if (cmd.observationRevision !== latest) throw new MockFailure('revision_conflict', 'The observation changed. Refresh the task.')
      if (cmd.correction !== undefined && (!cmd.correction.trim() || !cmd.reason?.trim()))
        throw new MockFailure('invalid', 'Enter a corrected value and a reason.')
      if (cmd.correction !== undefined && (obs.field_key === 'length' || obs.field_key === 'width') &&
          !/^\d+(\.\d+)?$/.test(cmd.correction.trim()))
        throw new MockFailure('invalid', 'Enter a number in metres.')
      const replacement: Observation = { ...obs, id: uuid(), raw_value: cmd.correction?.trim() ?? obs.raw_value,
        normalized_value: null, status: 'confirmed', revision: latest + 1, supersedes_id: obs.id,
        resolution_reason: cmd.reason ?? null }
      const checklist = task.checklist.map((r): FieldRow => r.key === row.key
        ? { ...r, state: 'confirmed', observationIds: [replacement.id] } : r)
      this.save(assess({ ...task, checklist, observations: [...task.observations, replacement] }))
      return
    }
    if (session.status !== 'ready_for_review') throw new MockFailure('blocked', 'Resolve the outstanding items before submitting.')
    this.save({ ...task, order: { ...task.order, status: 'submitted', revision: task.order.revision + 1 },
      session: { ...session, status: 'submitted', revision: session.revision + 1, next_action: null },
      report: { id: uuid(), version: (task.report?.version ?? 0) + 1, status: 'submitted', complete: true, unresolved: [] },
      review: undefined })
  }
}
export function currentObservation(task: WorkerTask, field: FieldKey) {
  const row = task.checklist.find((r) => r.key === field)
  return task.observations.find((o) => o.id === row?.observationIds.at(-1))
}
export { fieldLabels }
