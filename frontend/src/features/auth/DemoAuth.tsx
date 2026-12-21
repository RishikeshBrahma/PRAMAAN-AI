import { createContext, useContext, useState, type ReactNode } from 'react'
import { demoProfile } from '../tasks/fixtures'
import type { Profile } from '../../api/types'
import { clearDemoSession, demoSignedIn, markDemoSignedIn } from '../worker/demoStorage'

const Context = createContext<{
  profile: Profile | null
  signIn: () => void
  signOut: () => void
} | null>(null)
export function DemoAuthProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(() => demoSignedIn() ? demoProfile : null)
  return (
    <Context.Provider
      value={{ profile, signIn: () => { markDemoSignedIn(); setProfile(demoProfile) },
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
