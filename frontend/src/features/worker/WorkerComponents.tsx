import { Link } from 'react-router-dom'
import { Button } from '../../components/controls'
import { Notice, StatusBadge, type Status } from '../../components/feedback'
import { useWorker } from './WorkerProvider'
import { fieldLabels, type FieldRow, type Observation, type WorkerTask } from './fixtures'

export function path(id: string, view: string, params: Record<string, string> = {}) {
  const query = new URLSearchParams(params).toString()
  return '/tasks/' + id + '/' + view + (query ? '?' + query : '')
}
export function ActionLink({ to, children, secondary = false }: { to: string; children: React.ReactNode; secondary?: boolean }) {
  return <Link className={'button ' + (secondary ? 'secondary' : 'primary')} to={to}>{children}</Link>
}
export function WorkerError() {
  const { error, clearError } = useWorker()
  if (!error) return null
  if (error.code === 'revision_conflict') return <Notice error>
    <strong>Session changed</strong><p>{error.message}</p>
    <Button variant="secondary" onClick={clearError}>Review latest state</Button>
  </Notice>
  return <Notice error><p>{error.message}</p><Button variant="secondary" onClick={clearError}>Dismiss</Button></Notice>
}
const badge: Record<FieldRow['state'], Status> = {
  confirmed: 'confirmed', unconfirmed: 'unconfirmed', conflicting: 'attention', missing: 'unconfirmed',
}
export function FieldBadge({ state }: { state: FieldRow['state'] }) {
  return <StatusBadge status={badge[state]}>{state[0]!.toUpperCase() + state.slice(1)}</StatusBadge>
}
export function Checklist({ task, interactive = false }: { task: WorkerTask; interactive?: boolean }) {
  return <section className="panel stack-sm"><h2>Task checklist</h2>
    <ul className="worker-list">{task.checklist.map((row) => <li key={row.key} className="check-row">
      <span>{row.label}</span><FieldBadge state={row.state} />
      {interactive && row.state !== 'confirmed' && <Link className="text-button" to={row.state === 'conflicting'
        ? path(task.order.id, 'conflict', { field: row.key })
        : row.state === 'unconfirmed' ? path(task.order.id, 'confirm', { field: row.key })
        : path(task.order.id, 'capture', { kind: row.key === 'document_reference' ? 'document' : 'text', field: row.key })}>
        {row.state === 'conflicting' ? 'Resolve' : row.state === 'unconfirmed' ? 'Confirm' : 'Add'}
      </Link>}
    </li>)}</ul>
  </section>
}
export function displayValue(obs: Observation) {
  const v = obs.raw_value
  return (typeof v === 'string' || typeof v === 'number' ? String(v) : 'Value unavailable') + (obs.unit ? ' ' + obs.unit : '')
}
export function SourcePanel({ task, observation }: { task: WorkerTask; observation: Observation }) {
  const source = observation.sources[0]
  const evidence = task.evidence.find((e) => e.dto.id === source?.evidence_id)
  return <section className="panel stack-sm">
    <span className="eyebrow">Original source · {source?.modality ?? 'Unknown'}</span>
    <strong>{displayValue(observation)}</strong>
    {observation.source_quality?.includes('low_confidence') &&
      <Notice><strong>Low confidence</strong><p>Check the original source before confirming.</p></Notice>}
    {evidence?.transcript && <p className="source-text">{evidence.transcript}</p>}
    <span className="muted">{evidence?.label ?? 'Source details unavailable'}</span>
    {evidence && <Link className="text-button" to={path(task.order.id, 'source', { evidence: evidence.dto.id })}>View source details</Link>}
  </section>
}
export function ObservationHistory({ task }: { task: WorkerTask }) {
  const currentIds = new Set(task.checklist.flatMap((row) => row.observationIds))
  const history = task.observations.filter((observation) => !currentIds.has(observation.id))
  if (!history.length) return null
  return <details className="panel stack-sm">
    <summary className="history-summary">Historical observations</summary>
    <ul className="worker-list">{history.map((observation) => <li key={observation.id} className="check-row">
      <span>{fieldLabels[observation.field_key as keyof typeof fieldLabels] ?? observation.field_key} · {displayValue(observation)} · Historical</span>
      {observation.sources[0] && <Link className="text-button" to={path(task.order.id, 'source', {
        evidence: observation.sources[0].evidence_id,
      })}>View source</Link>}
    </li>)}</ul>
  </details>
}
export function Guidance({ title, children, tone = 'info' }: { title: string; children: React.ReactNode; tone?: 'info' | 'warning' | 'success' }) {
  return <div className={'worker-notice ' + tone} role="status"><strong>{title}</strong><p>{children}</p></div>
}
