import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { DemoAuthProvider, useDemoAuth } from '../features/auth/DemoAuth'
import { SignIn } from '../features/auth/SignIn'
import { TaskList } from '../features/tasks/TaskList'
import { WorkerJourney } from '../features/worker/WorkerJourney'
import { WorkerProvider } from '../features/worker/WorkerProvider'
import { OperationsPreview, Showcase } from '../features/showcase/Showcase'
import { Providers } from './Providers'

function RequireDemoAuth({ children }: { children: React.ReactNode }) {
  return useDemoAuth().profile ? children : <Navigate to="/" replace />
}
function WorkerSession({ children }: { children: React.ReactNode }) {
  return useDemoAuth().profile ? <WorkerProvider>{children}</WorkerProvider> : children
}
export function App() {
  return (
    <Providers>
      <DemoAuthProvider>
        <WorkerSession>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<SignIn />} />
            <Route
              path="/tasks"
              element={
                <RequireDemoAuth>
                  <TaskList />
                </RequireDemoAuth>
              }
            />
            <Route
              path="/tasks/:id"
              element={
                <RequireDemoAuth>
                  <WorkerJourney />
                </RequireDemoAuth>
              }
            />
            <Route
              path="/tasks/:id/:view"
              element={<RequireDemoAuth><WorkerJourney /></RequireDemoAuth>}
            />
            {import.meta.env.DEV && (
              <>
                <Route path="/showcase" element={<Showcase />} />
                <Route path="/preview/:role" element={<OperationsPreview />} />
              </>
            )}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
        </WorkerSession>
      </DemoAuthProvider>
    </Providers>
  )
}
