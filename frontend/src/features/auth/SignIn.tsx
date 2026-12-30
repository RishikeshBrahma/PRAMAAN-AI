import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Navigate, useNavigate } from 'react-router-dom'
import { AuthLayout, PageHeading } from '../../layouts/Layouts'
import { Button, TextInput } from '../../components/controls'
import { Notice } from '../../components/feedback'
import { useDemoAuth } from './DemoAuth'
import { useState } from 'react'
import { Select } from '../../components/controls'
import { roleHome, roleLabel, roles, type Role } from './roles'

const schema = z.object({
  email: z.email('Enter a valid email address'),
  password: z.string().min(8, 'Use at least 8 characters'),
})
type Fields = z.infer<typeof schema>

export function SignIn() {
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Fields>({ resolver: zodResolver(schema) })
  const { profile, signIn } = useDemoAuth()
  const [role, setRole] = useState<Role>('worker')
  const navigate = useNavigate()
  if (profile) return <Navigate to={roleHome(profile.role)} replace />
  return (
    <form
      className="auth-form"
      onSubmit={handleSubmit(() => {
        signIn(role)
        navigate(roleHome(role))
      })}
    >
      <AuthLayout actions={<Button type="submit">Sign in</Button>}>
        <PageHeading
          context="Worker access"
          title="Sign in"
          description="Access your assigned field tasks."
        />
        <TextInput
          label="Email address"
          type="email"
          autoComplete="username"
          placeholder="name@company.com"
          error={errors.email?.message}
          {...register('email')}
        />
        <TextInput
          label="Password"
          type="password"
          autoComplete="current-password"
          placeholder="Enter password"
          error={errors.password?.message}
          {...register('password')}
        />
        <Notice>
          <strong>Local preview · browser fixtures only</strong>
          <p>
            Use any valid email and a password of at least 8 characters. No credentials are sent.
          </p>
        </Notice>
        <Select label="Preview role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
          {roles.map((r) => <option key={r} value={r}>{roleLabel[r]}</option>)}
        </Select>
      </AuthLayout>
    </form>
  )
}
