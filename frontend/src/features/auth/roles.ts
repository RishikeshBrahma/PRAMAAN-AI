import type { Profile } from '../../api/types'
import { demoProfile } from '../tasks/fixtures'

export type Role = Profile['role']
export const roles: Role[] = ['worker', 'supervisor', 'expert', 'admin']
export const roleLabel: Record<Role, string> = {
  worker: 'Worker', supervisor: 'Supervisor', expert: 'Expert', admin: 'Administrator',
}
export const roleHome = (role: Role) => role === 'worker' ? '/tasks' : '/manage/' + role
export const profiles: Record<Role, Profile> = {
  worker: demoProfile,
  supervisor: { id: '00000000-0000-4000-8000-000000000012', role: 'supervisor', display_name: 'Demo supervisor' },
  expert: { id: '00000000-0000-4000-8000-000000000013', role: 'expert', display_name: 'Demo expert' },
  admin: { id: '00000000-0000-4000-8000-000000000014', role: 'admin', display_name: 'Demo administrator' },
}
