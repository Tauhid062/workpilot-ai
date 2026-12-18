import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, Loader2, XCircle } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'
import { Button } from '@/components/ui/button'
import { authApi } from '@/features/auth/api'
import { AuthLayout } from '@/layouts/auth-layout'
import { errorMessage } from '@/lib/errors'
import { api } from '@/services/api'
import { useAuthStore } from '@/store/auth'
import type { User } from '@/types/api'

export function VerifyEmailPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const status = useAuthStore((s) => s.status)
  const setUser = useAuthStore((s) => s.setUser)

  const result = useQuery({
    queryKey: ['verify-email', token],
    queryFn: async () => {
      const res = await authApi.verify(token)
      if (useAuthStore.getState().status === 'authenticated') {
        setUser(await api<User>('/auth/me/', { workspace: false }))
      }
      return res
    },
    enabled: !!token,
    retry: false,
    staleTime: Infinity,
  })

  const next = status === 'authenticated' ? '/app' : '/login'

  if (!token || result.isError) {
    return (
      <AuthLayout title="We couldn't confirm your email">
        <div className="flex items-start gap-3 rounded-lg border bg-card p-4">
          <XCircle className="mt-0.5 size-5 shrink-0 text-destructive" />
          <p className="text-sm text-muted-foreground">
            {token ? errorMessage(result.error) : 'This link is missing its token.'} You can ask for a new link from your account.
          </p>
        </div>
        <Button asChild className="mt-6 w-full">
          <Link to={next}>{status === 'authenticated' ? 'Go to WorkPilot' : 'Sign in'}</Link>
        </Button>
      </AuthLayout>
    )
  }

  if (result.isPending) {
    return (
      <AuthLayout title="Confirming your email">
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" /> One moment…
        </div>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Email confirmed">
      <div className="flex items-start gap-3 rounded-lg border bg-card p-4">
        <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" />
        <p className="text-sm text-muted-foreground">
          <span className="font-medium text-foreground">{result.data.email}</span> is confirmed. You can now invite teammates and clients.
        </p>
      </div>
      <Button asChild className="mt-6 w-full">
        <Link to={next}>{status === 'authenticated' ? 'Continue' : 'Sign in'}</Link>
      </Button>
    </AuthLayout>
  )
}
