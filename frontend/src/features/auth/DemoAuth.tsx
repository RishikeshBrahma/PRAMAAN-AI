import { createContext, useContext, useState, type ReactNode } from 'react'
import { demoProfile } from '../tasks/fixtures'
import type { Profile } from '../../api/types'

const Context = createContext<{
  profile: Profile | null
  signIn: () => void
  signOut: () => void
} | null>(null)
export function DemoAuthProvider({ children }: { children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null)
  return (
    <Context.Provider
      value={{ profile, signIn: () => setProfile(demoProfile), signOut: () => setProfile(null) }}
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
