import { lazy, Suspense, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Dialog } from 'radix-ui'
import { Menu } from 'lucide-react'
import { Button, IconButton } from '../../components/controls'
import { Wordmark } from '../../components/Wordmark'
import { RouteLoading } from '../../app/RouteLoading'
import { WorkerShell } from '../../layouts/Layouts'
import { publicEnv } from '../../config/env'
import { useLiveContext } from './liveHooks'

const LiveTasks = lazy(() => import('./LiveTasks').then(m => ({ default: m.LiveTasks })))
const LiveTask = lazy(() => import('./LiveTask').then(m => ({ default: m.LiveTask })))
const LiveManagement = lazy(() => import('./LiveManagement').then(m => ({ default: m.LiveManagement })))

export function LiveWorkspace() {
  const { profile, signOut } = useLiveContext()
  const location = useLocation()
  const [menu, setMenu] = useState(false)
  const modeLabel = publicEnv.VITE_DATA_MODE === 'local'
    ? 'Local backend-connected · synthetic data · mock AI · resets on API restart'
    : 'Backend-connected workspace · processing follows backend policy'
  const role = profile.role
  const links = role === 'supervisor' ? [{ label: 'Work orders', path: '' }]
    : role === 'expert' ? [{ label: 'Review queue', path: '' }]
    : [{ label: 'Task templates', path: '' }, { label: 'Provider health', path: '/providers' },
      { label: 'Audit records', path: '/audit' }]
  const base = '/manage/' + role
  const navigation = <nav className="management-nav" aria-label="Workspace navigation">
    {links.map(link => <NavLink key={link.path} end={!link.path} to={base + link.path}
      onClick={() => setMenu(false)}>{link.label}</NavLink>)}
  </nav>
  if (role === 'worker') return <WorkerShell>
    <p role="status" className="muted">{modeLabel}</p>
    <div className="flex items-center justify-between gap-2">
      <span className="eyebrow">Worker workspace</span>
      <Button variant="secondary" onClick={() => void signOut()}>Sign out</Button>
    </div>
    <Suspense fallback={<RouteLoading />}><Routes>
      <Route path="/tasks" element={<LiveTasks />} />
      <Route path="/tasks/:orderId" element={<LiveTask />} />
      <Route path="/tasks/:orderId/:sessionId" element={<LiveTask />} />
      <Route path="*" element={<Navigate to="/tasks" replace />} />
    </Routes></Suspense>
  </WorkerShell>
  return <div className="ops-layout management-layout">
    <aside className="rail management-rail"><Wordmark /><p>Field operations</p>{navigation}</aside>
    <div className="ops-main">
      <header className="topbar management-topbar">
        <div className="management-menu"><Dialog.Root open={menu} onOpenChange={setMenu}>
          <Dialog.Trigger asChild><IconButton label="Open navigation"><Menu size={20} /></IconButton></Dialog.Trigger>
          <Dialog.Portal><Dialog.Overlay className="dialog-overlay" />
            <Dialog.Content className="dialog-content panel stack">
              <Dialog.Title>Navigation</Dialog.Title><Dialog.Description>Workspace navigation</Dialog.Description>
              {navigation}<Dialog.Close asChild><Button variant="secondary">Close</Button></Dialog.Close>
            </Dialog.Content></Dialog.Portal>
        </Dialog.Root></div>
        <span>{role} workspace</span><Button variant="secondary" onClick={() => void signOut()}>Sign out</Button>
      </header>
      <main className="content stack management-content"><p role="status" className="muted">{modeLabel}</p>
        <Suspense fallback={<RouteLoading />}><LiveManagement role={role} view={location.pathname.slice(base.length)} /></Suspense>
      </main>
    </div>
  </div>
}
