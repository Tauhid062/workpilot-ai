import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { PasswordInput } from '@/components/app/password-input'
import { Button } from '@/components/ui/button'
import { authApi } from '@/features/auth/api'
import { resetSchema } from '@/features/auth/schemas'
import { AuthLayout } from '@/layouts/auth-layout'
import { ApiError } from '@/services/api'

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const uid = params.get('uid') ?? ''
  const token = params.get('token') ?? ''
  const form = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema), defaultValues: { password: '', confirm: '' } })
  const { errors } = form.formState

  if (!uid || !token) {
    return (
      <AuthLayout title="This link isn't complete" subtitle="Open the reset link from your email again, or request a new one.">
        <Button asChild className="w-full">
          <Link to="/forgot-password">Request a new link</Link>
        </Button>
      </AuthLayout>
    )
  }

  const onSubmit = form.handleSubmit(async ({ password }) => {
    try {
      await authApi.reset({ uid, token, new_password: password })
      toast.success('Password updated. Sign in with your new password.')
      navigate('/login', { replace: true })
    } catch (e) {
      const msg = e instanceof ApiError ? (e.fieldErrors().new_password ?? e.message) : 'Something went wrong. Please try again.'
      form.setError('root', { message: msg })
    }
  })

  return (
    <AuthLayout title="Choose a new password">
      <form onSubmit={onSubmit} noValidate className="grid gap-4">
        {errors.root && (
          <div role="alert" className="rounded-md border border-destructive/30 bg-destructive-soft px-3 py-2 text-sm text-destructive">
            {errors.root.message}{' '}
            <Link to="/forgot-password" className="font-medium underline">
              Get a new link
            </Link>
          </div>
        )}
        <FormField id="password" label="New password" error={errors.password?.message}>
          <PasswordInput id="password" autoComplete="new-password" {...form.register('password')} aria-invalid={!!errors.password} />
        </FormField>
        <FormField id="confirm" label="Confirm password" error={errors.confirm?.message}>
          <PasswordInput id="confirm" autoComplete="new-password" {...form.register('confirm')} aria-invalid={!!errors.confirm} />
        </FormField>
        <Button type="submit" size="lg" className="w-full" loading={form.formState.isSubmitting}>
          Update password
        </Button>
      </form>
    </AuthLayout>
  )
}
