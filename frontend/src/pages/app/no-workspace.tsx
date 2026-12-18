import { Building2, Inbox, Plus } from 'lucide-react'
import { Link, Outlet } from 'react-router'
import { toast } from 'sonner'
import { RoleBadge } from '@/components/app/role-badge'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { useAcceptMyInvitation, useMyInvitations } from '@/features/team/api'
import { useActiveWorkspace } from '@/features/workspace/api'
import { useSwitchWorkspace } from '@/features/workspace/use-workspace-sync'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/utils'

/** Pages inside a workspace. Without one, show how to get one. */
export function RequireWorkspace() {
  const { workspace, workspaces, isLoading, isError, refetch, error } = useActiveWorkspace()
  if (isLoading) return <PageSkeleton />
  if (isError) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
  if (workspaces.length === 0) return <NoWorkspacePage />
  if (!workspace) return <PageSkeleton />
  return <Outlet />
}

export function PageSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      <Skeleton className="h-8 w-56" />
      <Skeleton className="h-4 w-80" />
      <div className="grid gap-4 pt-2 sm:grid-cols-3">
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
        <Skeleton className="h-28" />
      </div>
    </div>
  )
}

export function NoWorkspacePage() {
  const invites = useMyInvitations(true)
  const accept = useAcceptMyInvitation()
  const switchTo = useSwitchWorkspace()

  return (
    <div className="mx-auto max-w-2xl space-y-6 py-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">You're not in a workspace yet</h1>
        <p className="mt-1 text-muted-foreground">Accept an invitation from your team, or start a workspace of your own.</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Invitations for you</CardTitle>
          <CardDescription>Invitations sent to your email address show up here.</CardDescription>
        </CardHeader>
        <CardContent>
          {invites.isLoading ? (
            <Skeleton className="h-14" />
          ) : invites.isError ? (
            <ErrorState message={errorMessage(invites.error)} onRetry={() => invites.refetch()} className="py-6" />
          ) : invites.data && invites.data.length > 0 ? (
            <ul className="divide-y">
              {invites.data.map((inv) => (
                <li key={inv.id} className="flex flex-wrap items-center gap-3 py-3">
                  <Building2 className="size-5 text-muted-foreground" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{inv.organization_name}</p>
                    <p className="text-xs text-muted-foreground">
                      {inv.invited_by_name ? `From ${inv.invited_by_name} · ` : ''}expires {formatDate(inv.expires_at)}
                    </p>
                  </div>
                  <RoleBadge role={inv.role} />
                  <Button
                    size="sm"
                    loading={accept.isPending && accept.variables === inv.id}
                    onClick={() =>
                      accept.mutate(inv.id, {
                        onSuccess: (w) => {
                          switchTo(w.organization.id)
                          toast.success(`You joined ${w.organization.name}.`)
                        },
                        onError: (e) => toast.error(errorMessage(e)),
                      })
                    }
                  >
                    Accept
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState icon={Inbox} title="No invitations yet" description="Ask your company owner or project manager to invite this email address." className="py-6" />
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="flex-row items-center justify-between gap-4">
          <div>
            <CardTitle>Start your own workspace</CardTitle>
            <CardDescription>For your own clients and projects. You'll be its owner.</CardDescription>
          </div>
          <Button asChild variant="outline">
            <Link to="/app/workspaces/new">
              <Plus /> New workspace
            </Link>
          </Button>
        </CardHeader>
      </Card>
    </div>
  )
}
