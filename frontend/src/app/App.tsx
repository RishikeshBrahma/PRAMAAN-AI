import { BrowserRouter, Navigate, Outlet, Route, Routes, useParams } from 'react-router-dom'
import { DemoAuthProvider, useDemoAuth } from '../features/auth/DemoAuth'
import { SignIn } from '../features/auth/SignIn'
import { TaskList } from '../features/tasks/TaskList'
import { WorkerJourney } from '../features/worker/WorkerJourney'
import { WorkerProvider } from '../features/worker/WorkerProvider'
import { OperationsPreview, Showcase } from '../features/showcase/Showcase'
import { Providers } from './Providers'
import { LandingPage } from '../features/landing/LandingPage'
import { PublicDemo } from '../features/landing/PublicDemo'
import { ManagementWorkspace } from '../features/management/ManagementWorkspace'
import { roleHome, roleLabel, roles, type Role } from '../features/management/domain'

function RequireDemoAuth({ children }: { children: React.ReactNode }) {
  return useDemoAuth().profile ? children : <Navigate to="/login" replace />
}
function WorkspaceSession({ children }: { children: React.ReactNode }) {
  return <RequireDemoAuth><WorkerProvider>{children}</WorkerProvider></RequireDemoAuth>
}
function RequireRole({ role, children }: { role: Role; children: React.ReactNode }) {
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
export function App() {
  return (
    <Providers>
      <DemoAuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<SignIn />} />
            <Route element={<WorkspaceSession><Outlet /></WorkspaceSession>}>
              <Route path="/tasks" element={<RequireRole role="worker"><Outlet /></RequireRole>}>
                <Route index element={<TaskList />} />
                <Route path=":id" element={<WorkerJourney />} />
                <Route path=":id/:view" element={<WorkerJourney />} />
              </Route>
              <Route path="/manage/:role/*" element={<ManagementRoute />} />
            </Route>
            <Route path="/demo" element={<PublicDemo />}>
              <Route index element={<TaskList />} />
              <Route path="tasks" element={<TaskList />} />
              <Route path="tasks/:id" element={<WorkerJourney />} />
              <Route path="tasks/:id/:view" element={<WorkerJourney />} />
            </Route>
            {import.meta.env.DEV && (
              <>
                <Route path="/showcase" element={<Showcase />} />
                <Route path="/preview/:role" element={<OperationsPreview />} />
              </>
            )}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </DemoAuthProvider>
    </Providers>
  )
}
