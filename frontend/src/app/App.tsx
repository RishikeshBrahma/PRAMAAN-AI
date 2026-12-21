import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { DemoAuthProvider, useDemoAuth } from '../features/auth/DemoAuth'
import { SignIn } from '../features/auth/SignIn'
import { TaskList } from '../features/tasks/TaskList'
import { WorkerJourney } from '../features/worker/WorkerJourney'
import { WorkerProvider } from '../features/worker/WorkerProvider'
import { OperationsPreview, Showcase } from '../features/showcase/Showcase'
import { Providers } from './Providers'
import { LandingPage } from '../features/landing/LandingPage'
import { PublicDemo } from '../features/landing/PublicDemo'

function RequireDemoAuth({ children }: { children: React.ReactNode }) {
  return useDemoAuth().profile ? children : <Navigate to="/login" replace />
}
function WorkerSession({ children }: { children: React.ReactNode }) {
  return <RequireDemoAuth><WorkerProvider>{children}</WorkerProvider></RequireDemoAuth>
}
export function App() {
  return (
    <Providers>
      <DemoAuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<SignIn />} />
            <Route path="/tasks" element={<WorkerSession><Outlet /></WorkerSession>}>
              <Route index element={<TaskList />} />
              <Route path=":id" element={<WorkerJourney />} />
              <Route path=":id/:view" element={<WorkerJourney />} />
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
