import { BrowserRouter, Navigate, Route, Routes, useParams } from 'react-router-dom'
import { DemoAuthProvider, useDemoAuth } from '../features/auth/DemoAuth'
import { SignIn } from '../features/auth/SignIn'
import { TaskList, TaskPreview } from '../features/tasks/TaskList'
import { OperationsPreview, Showcase } from '../features/showcase/Showcase'
import { Providers } from './Providers'

function RequireDemoAuth({ children }: { children: React.ReactNode }) {
  return useDemoAuth().profile ? children : <Navigate to="/" replace />
}
function TaskRoute() {
  const { id } = useParams()
  return <TaskPreview id={id} />
}
export function App() {
  return (
    <Providers>
      <DemoAuthProvider>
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
                  <TaskRoute />
                </RequireDemoAuth>
              }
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
      </DemoAuthProvider>
    </Providers>
  )
}
