import { DataTable, ObservationRow } from '../../components/data'
import { StatusBadge } from '../../components/feedback'
import { demoTasks } from '../tasks/fixtures'

export function OperationsContent({ expert }: { expert: boolean }) {
  if (expert) {
    return (
      <section className="stack" aria-label="Review workspace preview">
        <h2>Review workspace</h2>
        <p className="eyebrow">Synthetic layout study · No live review actions</p>
        <div className="review-grid">
          <section className="panel stack">
            <h3>Structured observations</h3>
            <ObservationRow label="Length" value="4.20 m" status="confirmed" />
            <ObservationRow label="Width" value="2.80 m" status="confirmed" />
          </section>
          <section className="panel stack">
            <p className="eyebrow">Original source · Document</p>
            <h3>Survey record</h3>
            <p>Page 2 · Region 1</p>
            <p className="muted">Synthetic source preview</p>
          </section>
        </div>
      </section>
    )
  }
  return (
    <section className="stack" aria-label="Work orders dashboard preview">
      <p className="eyebrow">Synthetic layout study</p>
      <div className="metrics-grid">
        <div className="panel stack-sm">
          <span className="eyebrow">Active</span>
          <strong className="text-xl">
            {demoTasks.filter((t) => t.order.status === 'in_progress').length}
          </strong>
        </div>
        <div className="panel stack-sm">
          <span className="eyebrow">Submitted</span>
          <strong className="text-xl">
            {demoTasks.filter((t) => t.order.status === 'submitted').length}
          </strong>
        </div>
      </div>
      <div className="panel">
        <DataTable
          caption="Synthetic work orders"
          rows={demoTasks}
          rowKey={(t) => t.order.id}
          columns={[
            { heading: 'Order', cell: (t) => t.label },
            { heading: 'Site', cell: (t) => t.order.site },
            {
              heading: 'Status',
              cell: (t) =>
                t.order.status === 'submitted' ? (
                  <StatusBadge status="confirmed">Submitted</StatusBadge>
                ) : (
                  <StatusBadge status="processing">In progress</StatusBadge>
                ),
            },
          ]}
        />
      </div>
    </section>
  )
}
