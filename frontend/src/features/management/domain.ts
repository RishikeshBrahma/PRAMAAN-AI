import type { Profile } from '../../api/types'
import { demoProfile } from '../tasks/fixtures'
import { fieldLabels, MockFailure, type DossierSnapshot, type FieldKey, type ReviewResult, type WorkerTask } from '../worker/fixtures'

export type Role = Profile['role']
export const roles: Role[] = ['worker', 'supervisor', 'expert', 'admin']
export const roleLabel: Record<Role, string> = {
  worker: 'Worker', supervisor: 'Supervisor', expert: 'Expert', admin: 'Administrator',
}
export const roleHome = (role: Role) => role === 'worker' ? '/tasks' : '/manage/' + role
export const profiles: Record<Role, Profile> = {
  worker: demoProfile,
  supervisor: { id: '00000000-0000-4000-8000-000000000012', role: 'supervisor', display_name: 'Demo supervisor' },
  expert: { id: '00000000-0000-4000-8000-000000000013', role: 'expert', display_name: 'Demo expert' },
  admin: { id: '00000000-0000-4000-8000-000000000014', role: 'admin', display_name: 'Demo administrator' },
}
export function requireRole(actual: Role, expected: Role) {
  if (actual !== expected) throw new MockFailure('denied', 'This action requires the ' + roleLabel[expected] + ' role.')
}
export function snapshotDossier(task: WorkerTask): DossierSnapshot {
  if (!task.report || !task.session) throw new MockFailure('blocked', 'No submitted dossier is available.')
  return structuredClone({ report: task.report, sessionRevision: task.session.revision,
    checklist: task.checklist, observations: task.observations, evidence: task.evidence,
    ...(task.intelligence ? { intelligence: task.intelligence } : {}) })
}
export function dossiersFor(task: WorkerTask): DossierSnapshot[] {
  if (task.dossiers) return task.dossiers
  if (!task.report || !task.session) return []
  // Older preview sessions contain one submitted report. Recover its canonical rows
  // from the recorded observations, including the field subsequently returned for rework.
  const checklist = task.checklist.map((row) => {
    const obs = task.observations.filter((o) => o.field_key === row.key && o.status === 'confirmed').at(-1)
    return obs ? { ...row, state: 'confirmed' as const, observationIds: [obs.id] } : row
  })
  return [snapshotDossier({ ...task, checklist, session: { ...task.session,
    revision: task.review?.session_revision ?? task.session.revision } })]
}
export type ReviewCommand = {
  reportId: string
  expectedVersion: number
  expectedSessionRevision: number
  outcome: ReviewResult['outcome']
  text: string
  observationIds: string[]
  reworkField?: FieldKey
}
export function applyReview(task: WorkerTask, role: Role, cmd: ReviewCommand): WorkerTask {
  requireRole(role, 'expert')
  if (task.order.reviewer_id !== profiles.expert.id || task.order.worker_id === profiles.expert.id)
    throw new MockFailure('denied', 'An independent assigned expert is required.')
  const session = task.session
  const dossier = dossiersFor(task).find((d) => d.report.id === cmd.reportId)
  if (!session || !dossier || task.report?.id !== cmd.reportId || task.report.version !== cmd.expectedVersion ||
      session.revision !== cmd.expectedSessionRevision || dossier.sessionRevision !== cmd.expectedSessionRevision ||
      session.status !== 'submitted')
    throw new MockFailure('revision_conflict', 'The dossier changed or has already been reviewed. Refresh the latest version.')
  if (!cmd.text.trim()) throw new MockFailure('invalid', 'Enter review remarks.')
  if (cmd.observationIds.some((id) => !dossier.observations.some((o) => o.id === id)))
    throw new MockFailure('invalid', 'A referenced observation is outside this dossier.')
  if (cmd.outcome === 'rework_requested' && (!cmd.reworkField || !Object.hasOwn(fieldLabels, cmd.reworkField)))
    throw new MockFailure('invalid', 'Select the field to recapture.')
  const review: ReviewResult = { id: crypto.randomUUID(), report_id: dossier.report.id, session_id: session.id,
    reviewer_id: profiles.expert.id, outcome: cmd.outcome, session_revision: dossier.sessionRevision,
    created_at: new Date().toISOString(), remarks: [{ text: cmd.text.trim(), observation_ids: cmd.observationIds, evidence_ids: [] }] }
  const rework = cmd.outcome === 'rework_requested'
  const checklist = rework ? task.checklist.map((r) => r.key === cmd.reworkField
    ? { ...r, state: 'missing' as const, observationIds: [] } : r) : task.checklist
  return { ...task, dossiers: dossiersFor(task), review, reviewHistory: [...(task.reviewHistory ?? (task.review ? [task.review] : [])), review],
    checklist, order: { ...task.order, status: rework ? 'in_progress' : cmd.outcome, revision: task.order.revision + 1 },
    session: { ...session, status: cmd.outcome, revision: session.revision + 1,
      ...(rework ? { completed: checklist.filter((r) => r.state === 'confirmed').length,
        issues: [{ code: 'missing', field_key: cmd.reworkField }],
        next_action: { type: cmd.reworkField === 'document_reference' ? 'request_document' : 'recapture',
          field_key: cmd.reworkField, instruction: 'Recapture ' + fieldLabels[cmd.reworkField!] + ' for expert review.',
          reason: 'Expert requested rework' } } : { next_action: null }) } }
}
