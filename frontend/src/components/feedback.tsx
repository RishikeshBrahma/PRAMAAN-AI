import type { ReactNode } from 'react'
export type Status =
  'confirmed' | 'attention' | 'invalid' | 'processing' | 'unconfirmed' | 'escalated'

export function StatusBadge({ status, children }: { status: Status; children?: ReactNode }) {
  return (
    <span className={'badge ' + status}>
      {children ?? status[0]?.toUpperCase() + status.slice(1)}
    </span>
  )
}
export function Progress({ value, total }: { value: number; total: number }) {
  const max = Math.max(1, total)
  const current = Math.max(0, Math.min(value, max))
  return (
    <div className="stack-sm">
      <div className="progress-label">
        <span>Checklist progress</span>
        <strong>
          {current} of {total} confirmed
        </strong>
      </div>
      <progress
        className="native-progress"
        value={current}
        max={max}
        aria-label="Checklist progress"
      />
    </div>
  )
}
export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return (
    <div className={'notice' + (error ? ' error' : '')} role={error ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
export function Skeleton({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" aria-label={label} className="skeleton">
      <span className="sr-only">{label}</span>
    </div>
  )
}
export function EmptyState({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel stack-sm">
      <h2>{title}</h2>
      <p className="muted">{children}</p>
    </section>
  )
}
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="notice error stack-sm" role="alert">
      <p>{message}</p>
      {onRetry && (
        <button className="button secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}
export function Toast({ message, onDismiss }: { message: string; onDismiss: () => void }) {
  return (
    <div className="notice flex items-center justify-between gap-2" role="status">
      <span>{message}</span>
      <button type="button" className="button secondary" onClick={onDismiss}>
        Dismiss
      </button>
    </div>
  )
}
