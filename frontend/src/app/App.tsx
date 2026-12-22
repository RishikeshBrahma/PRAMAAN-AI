import { lazy, Suspense } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { DemoAuthProvider } from '../features/auth/DemoAuth'
import { LandingPage } from '../features/landing/LandingPage'
import { RouteLoading } from './RouteLoading'
import { RouteErrorBoundary } from './RouteErrorBoundary'
import { publicEnv } from '../config/env'

const SignIn = lazy(() => import('../features/auth/SignIn').then((m) => ({ default: m.SignIn })))
const WorkspaceRoutes = lazy(() => import('./WorkspaceRoutes').then((m) => ({ default: m.WorkspaceRoutes })))
const PublicRoutes = lazy(() => import('./PublicRoutes').then((m) => ({ default: m.PublicRoutes })))
const LiveRoutes = lazy(() => import('./LiveRoutes').then((m) => ({ default: m.LiveRoutes })))
const Showcase = import.meta.env.DEV && publicEnv.VITE_DATA_MODE === 'mock'
  ? lazy(() => import('../features/showcase/Showcase').then((m) => ({ default: m.Showcase }))) : null
const OperationsPreview = import.meta.env.DEV && publicEnv.VITE_DATA_MODE === 'mock'
  ? lazy(() => import('../features/showcase/Showcase').then((m) => ({ default: m.OperationsPreview }))) : null

export function App() {
  return <DemoAuthProvider><BrowserRouter>
    <RouteErrorBoundary><Suspense fallback={<RouteLoading />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        {publicEnv.VITE_DATA_MODE === 'mock' && <Route path="/login" element={<SignIn />} />}
        <Route path="/demo/*" element={<PublicRoutes />} />
        {Showcase && OperationsPreview && <>
          <Route path="/showcase" element={<Showcase />} />
          <Route path="/preview/:role" element={<OperationsPreview />} />
        </>}
        <Route path="/*" element={publicEnv.VITE_DATA_MODE === 'live' ? <LiveRoutes /> : <WorkspaceRoutes />} />
      </Routes>
    </Suspense></RouteErrorBoundary>
  </BrowserRouter></DemoAuthProvider>
}
