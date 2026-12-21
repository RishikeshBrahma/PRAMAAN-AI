import { z } from 'zod'
import type { WorkerTask } from './fixtures'

// This storage is for the synthetic preview only. It never contains credentials or files.
const AUTH_KEY = 'pramaan-demo-auth-v1'
const ROLE_KEY = 'pramaan-demo-role-v1'
const TASKS_KEY = 'pramaan-demo-tasks-v1'
const field = z.enum(['site_reference', 'length', 'width', 'photo_record', 'document_reference'])
const modality = z.enum(['text', 'audio', 'image', 'document'])
const revision = z.number().int().nonnegative()
const action = z.object({ type: z.string(), field_key: z.string().nullable().optional(),
  instruction: z.string().optional() }).passthrough()
const session = z.object({ id: z.string(), order_id: z.string(), status: z.string(), revision,
  completed: revision, required: revision, issues: z.array(z.unknown()),
  next_action: action.nullable().optional() }).passthrough()
const observation = z.object({ id: z.string(), field_key: field, raw_value: z.unknown(),
  unit: z.string().nullable().optional(), status: z.string(), revision,
  sources: z.array(z.object({ evidence_id: z.string(), modality }).passthrough()),
  source_quality: z.array(z.string()).nullable().optional() }).passthrough()
const checklist = z.array(z.object({ key: field, label: z.string(),
  state: z.enum(['confirmed', 'unconfirmed', 'conflicting', 'missing']), observationIds: z.array(z.string()) }))
const evidence = z.array(z.object({
  dto: z.object({ id: z.string(), session_id: z.string(), modality, status: z.string() }).passthrough(),
  label: z.string(), fingerprint: z.string(), quality: z.enum(['unchecked', 'unreadable']),
  transcript: z.string().optional(),
}))
const report = z.object({ id: z.string(), version: revision, status: z.string(), complete: z.boolean(),
  unresolved: z.array(z.unknown()) }).passthrough()
const intelligence = z.object({
  graph: z.object({ nodes: z.array(z.record(z.string(), z.unknown())), edges: z.array(z.record(z.string(), z.unknown())) }),
  rules: z.array(z.object({ rule_id: z.string(), version: revision, outcome: z.enum(['pass', 'fail', 'unknown']),
    inputs: z.array(z.string()), value: z.unknown().optional(), reason: z.string() })),
  issues: z.array(z.record(z.string(), z.unknown())),
  confidence: z.record(z.string(), z.object({ level: z.enum(['unknown', 'low', 'medium', 'high']), signals: z.array(z.string()) })),
  canonical: z.record(z.string(), z.string()), planning: z.unknown().optional(),
}).passthrough()
const review = z.object({ id: z.string(), report_id: z.string(), session_id: z.string(), reviewer_id: z.string(),
  outcome: z.enum(['reviewed', 'rework_requested', 'escalated']), created_at: z.string(), session_revision: revision,
  remarks: z.array(z.object({ text: z.string(), observation_ids: z.array(z.string()), evidence_ids: z.array(z.string()) }).passthrough()) }).passthrough()
const dossier = z.object({ report, sessionRevision: revision, checklist, observations: z.array(observation), evidence,
  intelligence: intelligence.optional() })
const task = z.object({
  order: z.object({ id: z.string(), site: z.string(), status: z.string(), revision }).passthrough(),
  template: z.object({ name: z.string(), version: revision }).passthrough(),
  label: z.string(),
  session: session.nullable(),
  checklist,
  observations: z.array(observation),
  evidence, report: report.optional(), review: review.optional(),
  dossiers: z.array(dossier).optional(), reviewHistory: z.array(review).optional(),
  intelligence: intelligence.optional(),
  priority: z.enum(['low', 'medium', 'high']).optional(),
}).passthrough()
const tasksSchema = z.array(task).min(3).max(100)

function storage(): Storage | undefined {
  try { return window.sessionStorage } catch { return undefined }
}
export function demoSignedIn() {
  try { return storage()?.getItem(AUTH_KEY) === 'yes' } catch { return false }
}
export function markDemoSignedIn(role: string = 'worker') {
  try { storage()?.setItem(AUTH_KEY, 'yes'); storage()?.setItem(ROLE_KEY, role) } catch { /* Memory-only fallback. */ }
}
export function readDemoRole() {
  try { return storage()?.getItem(ROLE_KEY) } catch { return undefined }
}
export function clearDemoSession() {
  try { storage()?.removeItem(AUTH_KEY); storage()?.removeItem(ROLE_KEY); storage()?.removeItem(TASKS_KEY) } catch { /* Storage unavailable. */ }
}
export function readDemoTasks(): WorkerTask[] | undefined {
  try {
    if (!demoSignedIn()) return undefined
    const raw = storage()?.getItem(TASKS_KEY)
    if (!raw || raw.length > 1_000_000) return undefined
    const result = tasksSchema.safeParse(JSON.parse(raw))
    return result.success ? result.data as unknown as WorkerTask[] : undefined
  } catch { return undefined }
}
export function saveDemoTasks(tasks: WorkerTask[]) {
  try {
    if (demoSignedIn()) {
      const raw = JSON.stringify(tasks)
      if (raw.length <= 1_000_000) storage()?.setItem(TASKS_KEY, raw)
    }
  } catch { /* Keep the current in-memory session when storage is unavailable. */ }
}
