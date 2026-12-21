import { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { PublicDemo } from '../features/landing/PublicDemo'
import { TaskList } from '../features/tasks/TaskList'
import { Providers } from './Providers'
import { RouteLoading } from './RouteLoading'

const WorkerJourney = lazy(() => import('../features/worker/WorkerJourney').then((m) => ({ default: m.WorkerJourney })))

export function PublicRoutes() {
  return <Providers><Suspense fallback={<RouteLoading />}><Routes>
    <Route element={<PublicDemo />}>
      <Route index element={<TaskList />} />
      <Route path="tasks" element={<TaskList />} />
      <Route path="tasks/:id" element={<WorkerJourney />} />
      <Route path="tasks/:id/:view" element={<WorkerJourney />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></Suspense></Providers>
}
