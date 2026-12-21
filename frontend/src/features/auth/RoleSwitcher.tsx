import { useNavigate } from 'react-router-dom'
import { Select } from '../../components/controls'
import { roleHome, roleLabel, roles, type Role } from '../management/domain'
import { useDemoAuth } from './DemoAuth'

export function RoleSwitcher() {
  const { profile, switchRole } = useDemoAuth()
  const navigate = useNavigate()
  if (!profile) return null
  return <Select label="Preview role" value={profile.role} onChange={(e) => {
    const role = e.target.value as Role
    if (!roles.includes(role)) return
    switchRole(role)
    navigate(roleHome(role))
  }}>
    {roles.map((role) => <option key={role} value={role}>{roleLabel[role]}</option>)}
  </Select>
}
