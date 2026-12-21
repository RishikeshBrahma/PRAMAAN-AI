import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { useDemoAuth } from '../features/auth/DemoAuth'
import { roleHome, roleLabel, roles, type Role } from '../features/auth/roles'
import { WorkerProvider } from '../features/worker/WorkerProvider'
import { Providers } from './Providers'
import { RouteLoading } from './RouteLoading'

const TaskList = lazy(() => import('../features/tasks/TaskList').then((m) => ({ default: m.TaskList })))
const WorkerJourney = lazy(() => import('../features/worker/WorkerJourney').then((m) => ({ default: m.WorkerJourney })))
const ManagementWorkspace = lazy(() => import('../features/management/ManagementWorkspace')
  .then((m) => ({ default: m.ManagementWorkspace })))

function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const { profile } = useDemoAuth()
  if (!profile) return <Navigate to="/login" replace />
  if (profile.role !== role) return <main className="content stack">
    <h1>Permission denied</h1><p>This preview requires the {roleLabel[role]} role.</p>
    <a className="button secondary" href={roleHome(profile.role)}>Return to your workspace</a>
  </main>
  return children
}
function ManagementRoute() {
  const { role: parameter } = useParams()
  const role = parameter as Role
  if (!roles.includes(role) || role === 'worker') return <Navigate to="/" replace />
  return <RequireRole role={role}><ManagementWorkspace role={role} /></RequireRole>
}
export function WorkspaceRoutes() {
  const { profile } = useDemoAuth()
  const { pathname } = useLocation()
  if (!/^\/(tasks|manage)(\/|$)/.test(pathname)) return <Navigate to="/" replace />
  if (!profile) return <Navigate to="/login" replace />
  return <Providers><WorkerProvider><Suspense fallback={<RouteLoading />}>
    <Routes>
      <Route path="tasks" element={<RequireRole role="worker"><Outlet /></RequireRole>}>
        <Route index element={<TaskList />} />
        <Route path=":id" element={<WorkerJourney />} />
        <Route path=":id/:view" element={<WorkerJourney />} />
      </Route>
      <Route path="manage/:role/*" element={<ManagementRoute />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </Suspense></WorkerProvider></Providers>
}
