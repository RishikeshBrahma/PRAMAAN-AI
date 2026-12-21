import { z } from 'zod'
import type { WorkerTask } from './fixtures'

// This storage is for the synthetic preview only. It never contains credentials or files.
const AUTH_KEY = 'pramaan-demo-auth-v1'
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
const task = z.object({
  order: z.object({ id: z.string(), site: z.string(), status: z.string(), revision }).passthrough(),
  template: z.object({ name: z.string(), version: revision }).passthrough(),
  label: z.string(),
  session: session.nullable(),
  checklist: z.array(z.object({ key: field, label: z.string(),
    state: z.enum(['confirmed', 'unconfirmed', 'conflicting', 'missing']), observationIds: z.array(z.string()) })),
  observations: z.array(observation),
  evidence: z.array(z.object({
    dto: z.object({ id: z.string(), session_id: z.string(), modality, status: z.string() }).passthrough(),
    label: z.string(), fingerprint: z.string(), quality: z.enum(['unchecked', 'unreadable']),
    transcript: z.string().optional(),
  })),
  report: z.object({ id: z.string(), version: revision, status: z.string(), complete: z.boolean(),
    unresolved: z.array(z.unknown()) }).passthrough().optional(),
  review: z.object({ outcome: z.string(), remarks: z.array(z.object({ text: z.string() }).passthrough()) })
    .passthrough().optional(),
}).passthrough()
const tasksSchema = z.array(task).length(3)

function storage(): Storage | undefined {
  try { return window.sessionStorage } catch { return undefined }
}
export function demoSignedIn() {
  try { return storage()?.getItem(AUTH_KEY) === 'yes' } catch { return false }
}
export function markDemoSignedIn() {
  try { storage()?.setItem(AUTH_KEY, 'yes') } catch { /* Memory-only fallback. */ }
}
export function clearDemoSession() {
  try { storage()?.removeItem(AUTH_KEY); storage()?.removeItem(TASKS_KEY) } catch { /* Storage unavailable. */ }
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
