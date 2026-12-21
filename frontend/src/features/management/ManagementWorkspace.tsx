import { Navigate, Route, Routes } from 'react-router-dom'
import { lazy, Suspense } from 'react'
import { useQuery } from '@tanstack/react-query'
import { EmptyState, ErrorState, Skeleton } from '../../components/feedback'
import { useWorker } from '../worker/WorkerProvider'
import type { Role } from './domain'
import { ManagementLayout } from './ManagementLayout'
import { RouteLoading } from '../../app/RouteLoading'

const SupervisorOverview = lazy(() => import('./Supervisor').then((m) => ({ default: m.SupervisorOverview })))
const SupervisorOrders = lazy(() => import('./Supervisor').then((m) => ({ default: m.SupervisorOrders })))
const CreateOrder = lazy(() => import('./Supervisor').then((m) => ({ default: m.CreateOrder })))
const OrderDetail = lazy(() => import('./Supervisor').then((m) => ({ default: m.OrderDetail })))
const DossierDetail = lazy(() => import('./Expert').then((m) => ({ default: m.DossierDetail })))
const ReviewHistory = lazy(() => import('./Expert').then((m) => ({ default: m.ReviewHistory })))
const ReviewQueue = lazy(() => import('./Expert').then((m) => ({ default: m.ReviewQueue })))
const AuditDetail = lazy(() => import('./Administrator').then((m) => ({ default: m.AuditDetail })))
const AuditView = lazy(() => import('./Administrator').then((m) => ({ default: m.AuditView })))
const ProvidersView = lazy(() => import('./Administrator').then((m) => ({ default: m.ProvidersView })))
const RolesView = lazy(() => import('./Administrator').then((m) => ({ default: m.RolesView })))
const TemplateDetail = lazy(() => import('./Administrator').then((m) => ({ default: m.TemplateDetail })))
const Templates = lazy(() => import('./Administrator').then((m) => ({ default: m.Templates })))

export function ManagementWorkspace({ role }: { role: Exclude<Role, 'worker'> }) {
  const { store, scenario, setScenario } = useWorker()
  const query = useQuery({ queryKey: ['management-preview', role, scenario], queryFn: () => store.list(scenario) })
  return <ManagementLayout role={role}>
    {query.isPending ? <Skeleton label="Loading workspace" /> : query.isError ? <ErrorState
      message={query.error.message} onRetry={() => { setScenario('normal'); void query.refetch() }} />
      : scenario === 'empty' ? <EmptyState title="No workspace records">Return to preview conditions to restore synthetic records.</EmptyState>
      : <Suspense fallback={<RouteLoading />}>{role === 'supervisor' ? <Routes>
        <Route index element={<SupervisorOverview />} /><Route path="orders" element={<SupervisorOrders />} />
        <Route path="orders/new" element={<CreateOrder />} /><Route path="orders/:id" element={<OrderDetail />} />
        <Route path="dossiers/:id" element={<DossierDetail />} /><Route path="*" element={<Navigate to="/manage/supervisor" replace />} />
      </Routes> : role === 'expert' ? <Routes>
        <Route index element={<ReviewQueue />} /><Route path="dossiers" element={<ReviewQueue all />} />
        <Route path="dossiers/:id" element={<DossierDetail editable />} /><Route path="history" element={<ReviewHistory />} />
        <Route path="*" element={<Navigate to="/manage/expert" replace />} />
      </Routes> : <Routes>
        <Route index element={<Templates />} /><Route path="templates/:id" element={<TemplateDetail />} />
        <Route path="roles" element={<RolesView />} /><Route path="providers" element={<ProvidersView />} />
        <Route path="audit" element={<AuditView />} /><Route path="audit/:id" element={<AuditDetail />} />
        <Route path="*" element={<Navigate to="/manage/admin" replace />} />
      </Routes>}</Suspense>}
  </ManagementLayout>
}
