import type { ReactNode } from 'react'
import { FileUp } from 'lucide-react'
import { StatusBadge, type Status } from './feedback'

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  caption,
}: {
  rows: T[]
  columns: { heading: string; cell: (row: T) => ReactNode }[]
  rowKey: (row: T) => string
  caption: string
}) {
  return (
    <div className="table-scroll">
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => (
              <th scope="col" key={c.heading}>
                {c.heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((c) => (
                <td key={c.heading}>{c.cell(row)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
export function EvidenceListItem({ title, source }: { title: string; source: string }) {
  return (
    <li className="panel stack-sm">
      <strong>{title}</strong>
      <span className="muted">{source}</span>
    </li>
  )
}
export function ObservationRow({
  label,
  value,
  status,
}: {
  label: string
  value: string
  status: Status
}) {
  return (
    <div className="observation-row">
      <span>{label}</span>
      <strong>{value}</strong>
      <StatusBadge status={status} />
    </div>
  )
}
export function FileUpload({
  label,
  accept,
  onChange,
}: {
  label: string
  accept: string
  onChange: (file: File | null) => void
}) {
  return (
    <label className="panel stack-sm">
      <span className="inline-flex items-center gap-2">
        <FileUp size={20} />
        {label}
      </span>
      <input type="file" accept={accept} onChange={(e) => onChange(e.target.files?.[0] ?? null)} />
    </label>
  )
}
