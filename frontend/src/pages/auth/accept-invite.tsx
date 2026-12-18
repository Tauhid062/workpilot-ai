import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, Loader2, XCircle } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { RoleBadge } from '@/components/app/role-badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { invitationApi } from '@/features/team/api'
import { workspaceKeys } from '@/features/workspace/api'
import { useLogout } from '@/features/auth/api'
import { AuthLayout } from '@/layouts/auth-layout'
import { errorMessage } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'

export function AcceptInvitePage() {
  const { token = '' } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { status, user } = useAuthStore()
  const logout = useLogout()
  const setActive = useWorkspaceStore((s) => s.setActiveOrg)
  const preview = useQuery({ queryKey: ['invite', token], queryFn: () => invitationApi.preview(token), retry: false })

  const accept = useMutation({
    mutationFn: () => invitationApi.accept(token),
    onSuccess: async (w) => {
      setActive(w.organization.id)
      await qc.invalidateQueries({ queryKey: workspaceKeys.all })
      toast.success(`You joined ${w.organization.name}.`)
      navigate(user?.is_onboarded ? '/app' : '/onboarding', { replace: true })
    },
    onError: (e) => toast.error(errorMessage(e)),
  })

  if (preview.isPending) {
    return (
      <AuthLayout title="Opening your invitation">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </AuthLayout>
    )
  }

  if (preview.isError) {
    return (
      <AuthLayout title="Invitation not found">
        <div className="flex items-start gap-3 rounded-lg border bg-card p-4 text-sm text-muted-foreground">
          <XCircle className="mt-0.5 size-5 shrink-0 text-destructive" />
          {errorMessage(preview.error)} Ask the person who invited you to send a new one.
        </div>
      </AuthLayout>
    )
  }

  const inv = preview.data
  const usable = inv.status === 'pending' && !inv.is_expired
  const next = encodeURIComponent(`/invite/${token}`)
  const emailMatches = user && user.email.toLowerCase() === inv.email.toLowerCase()

  return (
    <AuthLayout title={`Join ${inv.organization_name}`} subtitle={inv.invited_by_name ? `${inv.invited_by_name} invited you to WorkPilot AI.` : undefined}>
      <Card>
        <CardContent className="flex items-center gap-4">
          <span className="flex size-11 items-center justify-center rounded-lg bg-primary-soft text-primary-soft-foreground">
            <Building2 className="size-5" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate font-medium">{inv.organization_name}</p>
            <p className="truncate text-xs text-muted-foreground">Sent to {inv.email}</p>
          </div>
          <RoleBadge role={inv.role} />
        </CardContent>
      </Card>

      <div className="mt-6 grid gap-3">
        {!usable ? (
          <p className="text-sm text-muted-foreground">
            This invitation is {inv.is_expired ? 'expired' : inv.status}. Ask for a new one.
          </p>
        ) : status !== 'authenticated' ? (
          <>
            <Button asChild size="lg">
              <Link to={`/register?email=${encodeURIComponent(inv.email)}&next=${next}`}>Create an account to join</Link>
            </Button>
            <Button asChild variant="outline" size="lg">
              <Link to="/login" state={{ from: `/invite/${token}` }}>
                I already have an account
              </Link>
            </Button>
          </>
        ) : emailMatches ? (
          <Button size="lg" loading={accept.isPending} onClick={() => accept.mutate()}>
            Accept and join
          </Button>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">
              You're signed in as <span className="font-medium text-foreground">{user?.email}</span>, but this invitation is for{' '}
              <span className="font-medium text-foreground">{inv.email}</span>.
            </p>
            <Button variant="outline" onClick={() => logout.mutate()} loading={logout.isPending}>
              Sign out and switch account
            </Button>
          </>
        )}
      </div>
    </AuthLayout>
  )
}
