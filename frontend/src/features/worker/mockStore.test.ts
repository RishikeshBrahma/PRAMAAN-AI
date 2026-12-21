import { describe, expect, it } from 'vitest'
import { MockWorkerStore } from './mockStore'
import { MockFailure } from './fixtures'
import { clearDemoSession, markDemoSignedIn } from './demoStorage'

describe('offline worker adapter', () => {
  it('keeps public demo mutations separate from signed-in mock progress', async () => {
    markDemoSignedIn()
    const app = new MockWorkerStore()
    const publicDemo = new MockWorkerStore(false)
    const task = publicDemo.snapshot()[0]!
    await publicDemo.execute(task.order.id, { type: 'confirm', expected: task.session!.revision,
      observationId: task.checklist[3]!.observationIds[1]!, observationRevision: 2 }, 'normal')
    expect(publicDemo.snapshot()[0]!.checklist[3]!.state).toBe('confirmed')
    expect(app.snapshot()[0]!.checklist[3]!.state).toBe('conflicting')
    expect(new MockWorkerStore().snapshot()[0]!.checklist[3]!.state).toBe('conflicting')
    expect(sessionStorage.getItem('pramaan-demo-tasks-v1')).toBeNull()
  })
  it('restores the synthetic session after reload and clears it on sign out', async () => {
    markDemoSignedIn()
    const store = new MockWorkerStore()
    const task = store.snapshot()[0]!
    await store.execute(task.order.id, { type: 'confirm', expected: task.session!.revision,
      observationId: task.checklist[3]!.observationIds[1]!, observationRevision: 2 }, 'normal')
    const restored = new MockWorkerStore().snapshot()[0]!
    expect(restored).toEqual(store.snapshot()[0])
    clearDemoSession()
    expect(new MockWorkerStore().snapshot()[0]).toEqual(task)
  })
  it('ignores malformed stored data', () => {
    markDemoSignedIn()
    sessionStorage.setItem('pramaan-demo-tasks-v1', '{"invalid":true}')
    expect(new MockWorkerStore().snapshot()[0]!.checklist[3]!.state).toBe('conflicting')
  })
  it('starts an assignment and rejects stale and blocked submissions', async () => {
    const store = new MockWorkerStore()
    const task = store.snapshot()[2]!
    await store.execute(task.order.id, { type: 'start', expected: task.order.revision }, 'normal')
    const started = store.snapshot()[2]!
    expect(started.session?.status).toBe('needs_evidence')
    expect(started.session?.completed).toBe(0)
    await expect(store.execute(task.order.id, { type: 'submit', expected: 0 }, 'normal')).rejects.toMatchObject({ code: 'revision_conflict' })
    await expect(store.execute(task.order.id, { type: 'submit', expected: started.session!.revision }, 'normal')).rejects.toMatchObject({ code: 'blocked' })
  })
  it('preserves history, validates values and rejects duplicate evidence', async () => {
    const store = new MockWorkerStore()
    const task = store.snapshot()[0]!
    const command = { type: 'record' as const, expected: task.session!.revision, field: 'length' as const,
      value: 'bad', kind: 'text' as const, label: 'Typed note', fingerprint: 'sample' }
    await expect(store.execute(task.order.id, command, 'normal')).rejects.toBeInstanceOf(MockFailure)
    await store.execute(task.order.id, { ...command, value: '5.2' }, 'normal')
    const updated = store.snapshot()[0]!
    expect(updated.observations).toHaveLength(task.observations.length + 1)
    expect(updated.checklist.find((r) => r.key === 'length')?.state).toBe('unconfirmed')
    await expect(store.execute(task.order.id, { ...command, value: '5.2', expected: updated.session!.revision }, 'normal'))
      .rejects.toMatchObject({ code: 'duplicate' })
  })
  it('resolves a conflict with a new observation and completes only after confirmation', async () => {
    const store = new MockWorkerStore()
    const task = store.snapshot()[0]!
    await store.execute(task.order.id, { type: 'confirm', expected: task.session!.revision,
      observationId: task.checklist[3]!.observationIds[1]!, observationRevision: 2 }, 'normal')
    let current = store.snapshot()[0]!
    expect(current.observations).toHaveLength(task.observations.length + 1)
    expect(current.session?.status).toBe('needs_evidence')
    await store.execute(task.order.id, { type: 'record', expected: current.session!.revision,
      field: 'document_reference', value: 'Survey record', kind: 'document', label: 'Sample PDF', fingerprint: 'pdf' }, 'normal')
    current = store.snapshot()[0]!
    const observationId = current.checklist[4]!.observationIds[0]!
    const observation = current.observations.find((o) => o.id === observationId)!
    await store.execute(task.order.id, { type: 'confirm', expected: current.session!.revision,
      observationId, observationRevision: observation.revision }, 'normal')
    current = store.snapshot()[0]!
    expect(current.session?.status).toBe('ready_for_review')
    await store.execute(task.order.id, { type: 'submit', expected: current.session!.revision }, 'normal')
    expect(store.snapshot()[0]!.report?.status).toBe('submitted')
    await expect(store.execute(task.order.id, { type: 'submit', expected: store.snapshot()[0]!.session!.revision }, 'normal'))
      .rejects.toMatchObject({ code: 'blocked' })
  })
  it('simulates denied, unavailable and one stale revision', async () => {
    const store = new MockWorkerStore()
    await expect(store.list('denied')).rejects.toMatchObject({ code: 'denied' })
    await expect(store.list('unavailable')).rejects.toMatchObject({ code: 'unavailable' })
    expect(await store.list('empty')).toEqual([])
    const task = store.snapshot()[2]!
    store.setScenario('stale')
    await expect(store.execute(task.order.id, { type: 'start', expected: task.order.revision }, 'stale'))
      .rejects.toMatchObject({ code: 'revision_conflict' })
    await store.execute(task.order.id, { type: 'start', expected: store.snapshot()[2]!.order.revision }, 'stale')
    expect(store.snapshot()[2]!.session).toBeTruthy()
  })
  it('rejects concurrent updates based on the same revision', async () => {
    const store = new MockWorkerStore()
    const task = store.snapshot()[0]!
    const command = { type: 'confirm' as const, expected: task.session!.revision,
      observationId: task.checklist[3]!.observationIds[1]!, observationRevision: 2 }
    const outcomes = await Promise.allSettled([
      store.execute(task.order.id, command, 'normal'),
      store.execute(task.order.id, command, 'normal'),
    ])
    expect(outcomes.map((result) => result.status)).toEqual(['fulfilled', 'rejected'])
    expect(store.snapshot()[0]!.observations).toHaveLength(task.observations.length + 1)
  })
})
