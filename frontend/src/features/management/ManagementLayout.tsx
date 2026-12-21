import { useState, type ReactNode } from 'react'
import { Dialog } from 'radix-ui'
import { Menu } from 'lucide-react'
import { NavLink, Link, useLocation, useNavigate } from 'react-router-dom'
import { Button, IconButton, Select } from '../../components/controls'
import { Wordmark } from '../../layouts/Layouts'
import { RoleSwitcher } from '../auth/RoleSwitcher'
import { useDemoAuth } from '../auth/DemoAuth'
import { useWorker } from '../worker/WorkerProvider'
import type { Scenario } from '../worker/fixtures'
import { roleLabel, type Role } from './domain'

type ManagementRole = Exclude<Role, 'worker'>
const links: Record<ManagementRole, { label: string; path: string }[]> = {
  supervisor: [{ label: 'Operations overview', path: '' }, { label: 'Work orders', path: '/orders' }],
  expert: [{ label: 'Review queue', path: '' }, { label: 'Dossiers', path: '/dossiers' }, { label: 'Review history', path: '/history' }],
  admin: [{ label: 'Task templates', path: '' }, { label: 'Roles and users', path: '/roles' },
    { label: 'Provider health', path: '/providers' }, { label: 'Audit visibility', path: '/audit' }],
}
export function ManagementLayout({ role, children }: { role: ManagementRole; children: ReactNode }) {
  const { signOut } = useDemoAuth()
  const { scenario, setScenario } = useWorker()
  const navigate = useNavigate()
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const base = '/manage/' + role
  const nav = <nav className="management-nav" aria-label={roleLabel[role] + ' navigation'}>
    {links[role].map((item) => <NavLink key={item.path} end={!item.path} to={base + item.path}
      onClick={() => setMenuOpen(false)}>{item.label}</NavLink>)}
  </nav>
  const current = links[role].find((item) => item.path && location.pathname.startsWith(base + item.path))?.label
    ?? links[role][0]!.label
  return <div className="ops-layout management-layout">
    <aside className="rail management-rail"><Wordmark /><p>Field operations</p>{nav}<p>{roleLabel[role]} workspace</p></aside>
    <div className="ops-main">
      <header className="topbar management-topbar">
        <div className="management-menu">
          <Dialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
            <Dialog.Trigger asChild><IconButton label="Open navigation"><Menu size={20} /></IconButton></Dialog.Trigger>
            <Dialog.Portal><Dialog.Overlay className="dialog-overlay" /><Dialog.Content className="dialog-content panel stack">
              <Dialog.Title asChild><h2>Navigation</h2></Dialog.Title>
              <Dialog.Description>{roleLabel[role]} workspace</Dialog.Description>{nav}
              <Dialog.Close asChild><Button variant="secondary">Close</Button></Dialog.Close>
            </Dialog.Content></Dialog.Portal>
          </Dialog.Root>
        </div>
        <span>{roleLabel[role]} workspace</span><span className="eyebrow">Account · {roleLabel[role]}</span>
        <Button variant="secondary" onClick={() => { signOut(); navigate('/login') }}>Sign out</Button>
      </header>
      <main className="content stack management-content">
        <nav className="breadcrumbs" aria-label="Breadcrumb"><Link to={base}>{roleLabel[role]}</Link>
          <span aria-hidden="true">/</span><span aria-current="page">{current}</span></nav>
        <div className="management-preview"><RoleSwitcher /><p className="muted">Synthetic local workspace</p></div>
        {children}
        <details className="preview-conditions"><summary>Preview conditions</summary>
          <Select label="Mock response" value={scenario} onChange={(e) => setScenario(e.target.value as Scenario)}>
            <option value="normal">Normal</option><option value="slow">Slow loading</option>
            <option value="empty">No records</option><option value="denied">Permission denied</option>
            <option value="unavailable">Connection unavailable</option>
          </Select>
        </details>
      </main>
    </div>
  </div>
}
