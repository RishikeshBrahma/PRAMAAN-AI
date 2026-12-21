import { createContext, useContext, useState, type ReactNode } from 'react'
import type { Profile } from '../../api/types'
import { clearDemoSession, demoSignedIn, markDemoSignedIn, readDemoRole } from '../worker/demoStorage'
import { profiles, roles, type Role } from '../management/domain'

const Context = createContext<{
  profile: Profile | null
  signIn: (role?: Role) => void
  switchRole: (role: Role) => void
  signOut: () => void
} | null>(null)
export function DemoAuthProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(() => {
    const saved = readDemoRole()
    const role = roles.find((r) => r === saved) ?? 'worker'
    return demoSignedIn() ? profiles[role] : null
  })
  function signIn(role: Role = 'worker') { markDemoSignedIn(role); setProfile(profiles[role]) }
  return (
    <Context.Provider
      value={{ profile, signIn, switchRole: signIn,
        signOut: () => { clearDemoSession(); setProfile(null) } }}
    >
      {children}
    </Context.Provider>
  )
}
export function useDemoAuth() {
  const value = useContext(Context)
  if (!value) throw new Error('DemoAuthProvider is required')
  return value
}
