import type { components } from '../../api/generated'
import type { Order, Template } from '../../api/types'
import { demoTasks } from '../tasks/fixtures'

type Schema = components['schemas']
export type Session = Schema['Session']
export type Observation = Schema['Observation']
export type Evidence = Schema['Evidence']
export type ReviewResult = Schema['ReviewResult']
export type Report = Schema['Report']
export type Action = Schema['Action']
export type FieldKey = 'site_reference' | 'length' | 'width' | 'photo_record' | 'document_reference'
export type FieldState = 'confirmed' | 'unconfirmed' | 'conflicting' | 'missing'
export type Scenario = 'normal' | 'empty' | 'denied' | 'unavailable' | 'stale' | 'slow'
export type CaptureKind = 'text' | 'audio' | 'image' | 'document'
export type FieldRow = { key: FieldKey; label: string; state: FieldState; observationIds: string[] }
export type LocalEvidence = { dto: Evidence; label: string; fingerprint: string; quality: 'unchecked' | 'unreadable'; transcript?: string }
export type DossierSnapshot = {
  report: NonNullable<WorkerTask['report']>
  sessionRevision: number
  checklist: FieldRow[]
  observations: Observation[]
  evidence: LocalEvidence[]
  intelligence?: Schema['Snapshot']
}
export type WorkerTask = {
  order: Order
  template: Template
  label: string
  session: Session | null
  checklist: FieldRow[]
  observations: Observation[]
  evidence: LocalEvidence[]
  report?: Pick<Report, 'id' | 'version' | 'status' | 'complete' | 'unresolved'>
  review?: ReviewResult
  dossiers?: DossierSnapshot[]
  reviewHistory?: ReviewResult[]
  intelligence?: Schema['Snapshot']
  priority?: Schema['CreateOrder']['priority']
}
export type Command =
  | { type: 'start'; expected: number }
  | { type: 'record'; expected: number; field: FieldKey; value: string; kind: CaptureKind; label: string; fingerprint: string; transcript?: string }
  | { type: 'confirm'; expected: number; observationId: string; observationRevision: number; correction?: string; reason?: string }
  | { type: 'submit'; expected: number }
export class MockFailure extends Error {
  constructor(public code: 'revision_conflict' | 'duplicate' | 'invalid' | 'blocked' | 'denied' | 'unavailable', message: string) {
    super(message)
  }
}

const id = (n: number) => '00000000-0000-4000-8000-' + String(n).padStart(12, '0')
export const fieldLabels: Record<FieldKey, string> = {
  site_reference: 'Site reference', length: 'Length', width: 'Width',
  photo_record: 'Photo record', document_reference: 'Document reference',
}
export const syntheticValues: Record<FieldKey, string[]> = {
  site_reference: ['Site A', 'Site B'], length: ['4.20', '4.25', '4.30'], width: ['2.40', '2.80', '2.85'],
  photo_record: ['Photo recorded', 'Synthetic photo reviewed'],
  document_reference: ['Synthetic survey record', 'Corrected synthetic survey record'],
}
const keys = Object.keys(fieldLabels) as FieldKey[]
const action = (type: Action['type'], field: FieldKey | null, instruction: string): Action =>
  ({ type, field_key: field, instruction, reason: 'Synthetic fixture guidance' })
const askWidth = action('confirm', 'width', 'Resolve the conflicting width measurements.')
const template: Template = {
  ...demoTasks[0]!.template,
  fields: keys.map((key) => ({ key, required: true, kind: key === 'length' || key === 'width' ? 'number' : 'text',
    ...(key === 'length' || key === 'width' ? { unit: 'm' } : {}) })),
}
function source(n: number, modality: CaptureKind, label: string): LocalEvidence {
  return { dto: { id: id(n), session_id: id(201), modality, status: 'processed' },
    label, fingerprint: 'fixture-' + n, quality: 'unchecked' }
}
function observation(n: number, field: FieldKey, value: string | number, evidence: LocalEvidence,
  status: Observation['status'], revision = 1): Observation {
  return { id: id(n), field_key: field, raw_value: value, normalized_value: value,
    unit: field === 'length' || field === 'width' ? 'm' : null, status, revision,
    sources: [{ evidence_id: evidence.dto.id, modality: evidence.dto.modality }] }
}
function session(orderId: string, sessionId: string, status: string, completed: number, next: Action | null): Session {
  return { id: sessionId, order_id: orderId, status, revision: 2, completed, required: 5,
    next_action: next, issues: [] }
}
export function initialTasks(): WorkerTask[] {
  const first = demoTasks[0]!
  const sources = [source(301, 'text', 'EV-001 · Typed note'), source(302, 'audio', 'EV-002 · Synthetic audio transcript'),
    source(303, 'image', 'EV-003 · Synthetic photo'), source(304, 'audio', 'EV-004 · Synthetic audio transcript'),
    source(305, 'document', 'EV-005 · Synthetic document')]
  sources.forEach((s) => { s.dto.session_id = id(201) })
  sources[1]!.transcript = 'Synthetic length is 4.20 metres.'
  sources[3]!.transcript = 'Synthetic width is 2.40 metres.'
  const observations = [
    observation(401, 'site_reference', 'Site A', sources[0]!, 'confirmed'),
    observation(402, 'length', 4.2, sources[1]!, 'confirmed'),
    observation(403, 'photo_record', 'Photo recorded', sources[2]!, 'confirmed'),
    observation(404, 'width', 2.4, sources[3]!, 'conflicting'),
    observation(405, 'width', 2.8, sources[4]!, 'conflicting', 2),
  ]
  observations[3]!.source_quality = ['low_confidence']
  const checklist: FieldRow[] = [
    { key: 'site_reference', label: 'Site reference', state: 'confirmed', observationIds: [id(401)] },
    { key: 'length', label: 'Length', state: 'confirmed', observationIds: [id(402)] },
    { key: 'photo_record', label: 'Photo record', state: 'confirmed', observationIds: [id(403)] },
    { key: 'width', label: 'Width', state: 'conflicting', observationIds: [id(404), id(405)] },
    { key: 'document_reference', label: 'Document reference', state: 'missing', observationIds: [] },
  ]
  const submitted = demoTasks[1]!
  const reworkSession = { ...session(submitted.order.id, id(202), 'rework_requested', 4,
    action('request_document', 'document_reference', 'Verify the requested document reference.')), revision: 7 }
  const oldSources = sources.map((s, i) => ({ ...s, dto: { ...s.dto, id: id(310 + i), session_id: id(202) },
    fingerprint: 'previous-' + i }))
  const oldObservations = [
    observation(410, 'site_reference', 'Site C', oldSources[0]!, 'confirmed'),
    observation(411, 'length', 4.2, oldSources[1]!, 'confirmed'),
    observation(412, 'photo_record', 'Photo recorded', oldSources[2]!, 'confirmed'),
    observation(413, 'width', 2.8, oldSources[4]!, 'confirmed'),
    observation(414, 'document_reference', 'Survey record', oldSources[4]!, 'confirmed'),
  ]
  return [
    { ...first, order: { ...first.order, reviewer_id: id(13) }, template, session: { ...session(first.order.id, id(201), 'collecting', 3, askWidth),
      issues: [{ code: 'contradiction', field_key: 'width' }, { code: 'missing', field_key: 'document_reference' }] },
      checklist, observations, evidence: sources },
    { order: { ...submitted.order, reviewer_id: id(13) }, template, label: submitted.label, session: reworkSession,
      checklist: checklist.map((r) => ({ ...r, state: r.key === 'document_reference' ? 'missing' as const : 'confirmed' as const,
        observationIds: r.key === 'document_reference' ? [] : [oldObservations.find((o) => o.field_key === r.key)!.id] })),
      observations: oldObservations, evidence: oldSources,
      report: { id: id(501), version: 1, status: 'submitted', complete: true, unresolved: [] },
      review: { id: id(601), report_id: id(501), session_id: id(202), reviewer_id: id(13),
        outcome: 'rework_requested', remarks: [{ text: 'Please verify the document reference.',
          observation_ids: [], evidence_ids: [] }], created_at: '2026-01-12T10:00:00Z', session_revision: 7 } },
    { order: { ...first.order, id: id(103), site: 'Site B', status: 'assigned', revision: 1, reviewer_id: id(13) },
      template, label: 'WO-1046', session: null, checklist: keys.map((key) => ({
        key, label: fieldLabels[key], state: 'missing', observationIds: [],
      })), observations: [], evidence: [] },
  ]
}
