import { useContext, useState, type ReactNode } from 'react'
import { PublicDemoContext } from '../app/PublicDemoContext'
import { Link, NavLink } from 'react-router-dom'
import { SquareCheck, Menu } from 'lucide-react'
import { IconButton, Modal } from '../components/controls'

export function Wordmark() {
  return (
    <span className="wordmark">
      <SquareCheck size={22} aria-hidden="true" /> PRAMAAN AI
    </span>
  )
}
export function LanguageSelect() {
  const publicDemo = useContext(PublicDemoContext)
  const [language, setLanguage] = useState(() => publicDemo ? 'en' : localStorage.getItem('pramaan-language') ?? 'en')
  return (
    <select
      className="language-select"
      aria-label="Language"
      value={language}
      onChange={(e) => {
        setLanguage(e.target.value)
        if (!publicDemo) localStorage.setItem('pramaan-language', e.target.value)
      }}
    >
      <option value="en">English</option>
      <option value="hi">हिन्दी</option>
      <option value="or">ଓଡ଼ିଆ</option>
    </select>
  )
}
export function PageHeading({
  context,
  title,
  description,
}: {
  context: string
  title: string
  description: string
}) {
  return (
    <header className="page-heading">
      <p className="eyebrow">{context}</p>
      <h1>{title}</h1>
      <p className="muted">{description}</p>
    </header>
  )
}
export function AuthLayout({ children, actions }: { children: ReactNode; actions: ReactNode }) {
  return (
    <div className="auth-shell">
      <header className="topbar">
        <Wordmark />
        <LanguageSelect />
      </header>
      <main className="auth-content stack">{children}</main>
      <div className="action-bar">{actions}</div>
    </div>
  )
}
export function WorkerShell({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="shell worker-shell">
      <header className="topbar">
        <Wordmark />
        <LanguageSelect />
      </header>
      <main className="content worker-content stack">{children}</main>
      {actions && <div className="action-bar">{actions}</div>}
    </div>
  )
}

export function OperationsShell({
  role,
  children,
  links,
  onSignOut,
}: {
  role: 'Supervisor' | 'Expert'
  children: ReactNode
  links: { label: string; to: string }[]
  onSignOut?: () => void
}) {
  const navigation = (
    <nav className="menu-links" aria-label={role + ' navigation'}>
      {links.map((link) => (
        <NavLink key={link.to} to={link.to}>
          {link.label}
        </NavLink>
      ))}
    </nav>
  )
  return (
    <div className="ops-layout">
      <aside className="rail">
        <Wordmark />
        <p>Field operations</p>
        {navigation}
        <p>{role} workspace</p>
      </aside>
      <div className="ops-main">
        <header className="topbar">
          <div className="mobile-menu">
            <Modal
              trigger={
                <IconButton label="Open navigation">
                  <Menu size={20} />
                </IconButton>
              }
              title="Navigation"
              description={role + ' workspace'}
            >
              {navigation}
            </Modal>
          </div>
          <span>{role} workspace</span>
          <span className="eyebrow">Account · {role}</span>
          {onSignOut && (
            <button className="button secondary" onClick={onSignOut}>
              Sign out
            </button>
          )}
        </header>
        <main className="content stack">{children}</main>
      </div>
    </div>
  )
}
export function HomeLink() {
  return <Link to="/tasks">Your tasks</Link>
}
