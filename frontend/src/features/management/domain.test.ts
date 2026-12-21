import { describe, expect, it } from 'vitest'
import { MockWorkerStore } from '../worker/mockStore'
import type { WorkerTask } from '../worker/fixtures'
import { dossiersFor, profiles } from './domain'

const get = (store: MockWorkerStore, id: string): WorkerTask => store.snapshot().find((t) => t.order.id === id)!
async function confirmLatest(store: MockWorkerStore, id: string) {
  const task = get(store, id)
  const obs = task.observations.at(-1)!
  await store.execute(id, { type: 'confirm', expected: task.session!.revision,
    observationId: obs.id, observationRevision: obs.revision }, 'normal')
}
async function recordDocument(store: MockWorkerStore, id: string, fingerprint: string) {
  const task = get(store, id)
  await store.execute(id, { type: 'record', expected: task.session!.revision, field: 'document_reference',
    value: 'Corrected synthetic survey', kind: 'document', label: 'Synthetic document', fingerprint }, 'normal')
  await confirmLatest(store, id)
}
describe('management preview', () => {
  it('restricts assignment and requires an independent reviewer for submission', () => {
    const store = new MockWorkerStore(false)
    expect(() => store.createOrder('Site D', 'worker')).toThrow('requires')
    const id = store.createOrder('Site D', 'supervisor')
    expect(get(store, id).order.worker_id).toBeNull()
    expect(() => store.assignWorker(id, profiles.worker.id, 1, 'expert')).toThrow('requires')
    store.assignWorker(id, profiles.worker.id, 1, 'supervisor')
    expect(() => store.assignReviewer(id, profiles.expert.id, 1, 'supervisor')).toThrow('changed')
    store.assignReviewer(id, profiles.expert.id, 2, 'supervisor')
    expect(get(store, id).order.reviewer_id).toBe(profiles.expert.id)
  })
  it('keeps rework decisions attached to the old version and requires a new review', async () => {
    const store = new MockWorkerStore(false)
    const id = store.snapshot()[1]!.order.id
    await recordDocument(store, id, 'corrected')
    let task = get(store, id)
    await store.execute(id, { type: 'submit', expected: task.session!.revision }, 'normal')
    task = get(store, id)
    const v2 = dossiersFor(task).at(-1)!
    const command = { reportId: v2.report.id, expectedVersion: v2.report.version,
      expectedSessionRevision: v2.sessionRevision, outcome: 'rework_requested' as const,
      text: 'Recapture the document.', observationIds: [v2.checklist.at(-1)!.observationIds[0]!],
      reworkField: 'document_reference' as const }
    expect(() => store.reviewDossier(id, 'worker', command)).toThrow('requires')
    expect(() => store.reviewDossier(id, 'expert', { ...command, observationIds: ['outside'] })).toThrow('outside')
    store.reviewDossier(id, 'expert', command)
    expect(() => store.reviewDossier(id, 'expert', command)).toThrow('changed')
    const old = structuredClone(dossiersFor(get(store, id)))
    await recordDocument(store, id, 'second-correction')
    task = get(store, id)
    await store.execute(id, { type: 'submit', expected: task.session!.revision }, 'normal')
    task = get(store, id)
    expect(dossiersFor(task).slice(0, -1)).toEqual(old)
    expect(task.review).toBeUndefined()
    expect(task.reviewHistory?.at(-1)?.report_id).toBe(v2.report.id)
    const v3 = dossiersFor(task).at(-1)!
    store.reviewDossier(id, 'expert', { ...command, reportId: v3.report.id, expectedVersion: v3.report.version,
      expectedSessionRevision: v3.sessionRevision, outcome: 'reviewed', text: 'Reviewed independently.', observationIds: [] })
    expect(get(store, id).session?.status).toBe('reviewed')
    expect(get(store, id).reviewHistory?.at(-1)?.report_id).toBe(v3.report.id)
  })
  it('rejects stale, unassigned and mismatched review references', () => {
    const store = new MockWorkerStore(false)
    const task = store.snapshot()[1]!
    const d = dossiersFor(task)[0]!
    expect(() => store.reviewDossier(task.order.id, 'expert', { reportId: d.report.id, expectedVersion: d.report.version,
      expectedSessionRevision: d.sessionRevision, outcome: 'reviewed', text: 'Review', observationIds: [] })).toThrow('changed')
  })
  it('records escalation without certifying or transferring a decision', async () => {
    const store = new MockWorkerStore(false)
    const id = store.snapshot()[1]!.order.id
    await recordDocument(store, id, 'escalation-source')
    await store.execute(id, { type: 'submit', expected: get(store, id).session!.revision }, 'normal')
    const dossier = dossiersFor(get(store, id)).at(-1)!
    store.reviewDossier(id, 'expert', { reportId: dossier.report.id, expectedVersion: dossier.report.version,
      expectedSessionRevision: dossier.sessionRevision, outcome: 'escalated', text: 'Qualified review required.', observationIds: [] })
    expect(get(store, id).session?.status).toBe('escalated')
    expect(get(store, id).review?.report_id).toBe(dossier.report.id)
    expect(get(store, id).reviewHistory).toHaveLength(2)
  })
})
