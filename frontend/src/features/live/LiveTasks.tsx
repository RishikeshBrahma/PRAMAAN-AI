import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../../api/client'
import { PageHeading } from '../../layouts/Layouts'
import { EmptyState, ErrorState, Skeleton } from '../../components/feedback'
import { describeError, useLiveContext } from './liveHooks'

export function LiveTasks() {
  const { token, key } = useLiveContext()
  const orders = useQuery({ queryKey: [...key, 'my-orders'],
    queryFn: ({ signal }) => apiGet('/work-orders/my', { token, signal, timeoutMs: 90000 }) })
  const templates = useQuery({ queryKey: [...key, 'templates'],
    queryFn: ({ signal }) => apiGet('/templates', { token, signal, timeoutMs: 90000 }) })
  return <>
    <PageHeading context="Worker / Assignments" title="Your tasks" description="Select an authorized assignment." />
    {orders.isPending ? <Skeleton label="Loading assignments" />
      : orders.isError ? <ErrorState message={describeError(orders.error)} onRetry={() => void orders.refetch()} />
      : !orders.data.length ? <EmptyState title="No tasks">New assignments will appear here.</EmptyState>
      : <div className="stack">{orders.data.map(order => <article className="panel stack-sm" key={order.id}>
        <span className="eyebrow">{order.site}</span>
        <h2>{templates.data?.find(t => t.id === order.template_id)?.name ?? 'Assigned task'}</h2>
        <p>Status · {order.status}</p>
        <Link className="button primary" to={'/tasks/' + order.id}>Task details</Link>
      </article>)}</div>}
  </>
}
