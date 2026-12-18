import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { safeRedirect } from '@/lib/utils'
import { FormField } from '@/components/app/form-field'
import { PasswordInput } from '@/components/app/password-input'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useRegister } from '@/features/auth/api'
import { passwordStrength, registerSchema, type RegisterValues } from '@/features/auth/schemas'
import { AuthLayout } from '@/layouts/auth-layout'
import { handleFormError } from '@/lib/errors'
import { cn } from '@/lib/utils'

const meterColor = ['bg-muted', 'bg-destructive', 'bg-warning', 'bg-info', 'bg-success']

export function RegisterPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = params.get('next')
  const register = useRegister()
  const form = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: '', email: params.get('email') ?? '', password: '' },
  })
  const { errors } = form.formState
  const strength = passwordStrength(form.watch('password') ?? '')

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await register.mutateAsync(values)
      navigate(safeRedirect(next, '/onboarding'), { replace: true })
    } catch (e) {
      handleFormError(e, form.setError, ['full_name', 'email', 'password'])
    }
  })

  return (
    <AuthLayout
      title="Create your account"
      subtitle="Start free. No card needed."
      footer={
        <>
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="grid gap-4">
        <FormField id="full_name" label="Full name" error={errors.full_name?.message}>
          <Input id="full_name" autoComplete="name" placeholder="Ayesha Karim" aria-invalid={!!errors.full_name} {...form.register('full_name')} />
        </FormField>
        <FormField id="email" label="Work email" error={errors.email?.message}>
          <Input id="email" type="email" autoComplete="email" placeholder="you@company.com" aria-invalid={!!errors.email} {...form.register('email')} />
        </FormField>
        <FormField id="password" label="Password" error={errors.password?.message}>
          <PasswordInput id="password" autoComplete="new-password" aria-invalid={!!errors.password} {...form.register('password')} />
          <div className="mt-1 flex items-center gap-2" aria-live="polite">
            <div className="flex flex-1 gap-1">
              {[1, 2, 3, 4].map((i) => (
                <span key={i} className={cn('h-1 flex-1 rounded-full', i <= strength.score ? meterColor[strength.score] : 'bg-muted')} />
              ))}
            </div>
            <span className="w-14 text-right text-xs text-muted-foreground">{strength.label}</span>
          </div>
        </FormField>
        <Button type="submit" size="lg" className="mt-2 w-full" loading={register.isPending}>
          Create account
        </Button>
        <p className="text-center text-xs text-muted-foreground">We'll send a link to confirm your email.</p>
      </form>
    </AuthLayout>
  )
}
