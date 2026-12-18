import { MailPlus, RotateCw, Search, Trash2, UserPlus, Users, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { ROLE_LABELS, RoleBadge } from '@/components/app/role-badge'
import { EmptyState, ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useChangeRole, useInvitationAction, useInvitations, useMembers, useRemoveMember, useRoles } from '@/features/team/api'
import { useActiveWorkspace } from '@/features/workspace/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { formatDate, timeAgo } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import type { RoleKey } from '@/types/api'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { InviteDialog } from './invite-dialog'
import { WorkloadSection } from './workload'

export function TeamPage() {
  const me = useAuthStore((s) => s.user)!
  const { workspace } = useActiveWorkspace()
  const ws = workspace!
  const orgId = ws.organization.id
  const can = (p: string) => ws.permissions.includes(p)
  const [params, setParams] = useSearchParams()

  const [search, setSearch] = useState('')
  const [role, setRole] = useState('all')
  const [page, setPage] = useState(1)
  const debounced = useDebounced(search)
  const members = useMembers(orgId, { search: debounced || undefined, role: role === 'all' ? undefined : role, page, ordering: 'user__full_name' })
  const invitations = useInvitations(orgId, can('members.invite'))
  const roles = useRoles()
  const changeRole = useChangeRole(orgId)
  const remove = useRemoveMember(orgId)
  const inviteAction = useInvitationAction(orgId)

  const assignable = useMemo<RoleKey[]>(
    () => (roles.data ?? []).filter((r) => r.assignable_by.includes(ws.role)).map((r) => r.key),
    [roles.data, ws.role],
  )
  const inviteOpen = params.get('invite') === '1'
  const setInviteOpen = (o: boolean) => {
    const next = new URLSearchParams(params)
    if (o) next.set('invite', '1')
    else next.delete('invite')
    setParams(next, { replace: true })
  }
  const canInvite = can('members.invite') && assignable.length > 0
  const needsVerify = !me.is_email_verified
  const showWorkload = can('members.view') && ws.role !== 'client'
  const tab = showWorkload && params.get('tab') === 'workload' ? 'workload' : 'members'

  return (
    <div>
      <PageHeader
        title="Team"
        description={`People who can access ${ws.organization.name}.`}
        actions={
          canInvite &&
          (needsVerify ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <span tabIndex={0}>
                  <Button disabled>
                    <UserPlus /> Invite
                  </Button>
                </span>
              </TooltipTrigger>
              <TooltipContent>Confirm your email first</TooltipContent>
            </Tooltip>
          ) : (
            <Button onClick={() => setInviteOpen(true)}>
              <UserPlus /> Invite
            </Button>
          ))
        }
      />

      <Tabs
        value={tab}
        onValueChange={(v) => {
          const next = new URLSearchParams(params)
          if (v === 'members') next.delete('tab')
          else next.set('tab', v)
          setParams(next, { replace: true })
        }}
      >
        {showWorkload && (
          <TabsList className="mb-4">
            <TabsTrigger value="members">Members</TabsTrigger>
            <TabsTrigger value="workload">Skills and workload</TabsTrigger>
          </TabsList>
        )}
        {showWorkload && <TabsContent value="workload"><WorkloadSection /></TabsContent>}
        <TabsContent value="members">
      <Card>
        <div className="flex flex-col gap-2 border-b p-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              aria-label="Search members"
              placeholder="Search by name or email"
              className="pl-8"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
            />
          </div>
          <Select
            value={role}
            onValueChange={(v) => {
              setRole(v)
              setPage(1)
            }}
          >
            <SelectTrigger className="sm:w-48" aria-label="Filter by role">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All roles</SelectItem>
              {(Object.keys(ROLE_LABELS) as RoleKey[]).map((r) => (
                <SelectItem key={r} value={r}>
                  {ROLE_LABELS[r]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {members.isLoading ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : members.isError ? (
          <ErrorState message={errorMessage(members.error)} onRetry={() => members.refetch()} />
        ) : members.data!.results.length === 0 ? (
          <EmptyState icon={Users} title="No one matches" description="Try another name or role." />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Member</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead className="hidden md:table-cell">Joined</TableHead>
                  <TableHead className="w-12">
                    <span className="sr-only">Actions</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {members.data!.results.map((m) => {
                  const isMe = m.user.id === me.id
                  const canEditRole = can('members.manage') && !isMe && assignable.includes(m.role)
                  return (
                    <TableRow key={m.id}>
                      <TableCell>
                        <div className="flex items-center gap-3">
                          <UserAvatar name={m.user.full_name || m.user.email} src={m.user.avatar_url || undefined} />
                          <div className="min-w-0">
                            <p className="truncate font-medium">
                              {m.user.full_name || m.user.email} {isMe && <span className="text-muted-foreground">(you)</span>}
                            </p>
                            <p className="truncate text-xs text-muted-foreground">{m.user.email}</p>
                          </div>
                          {m.status === 'suspended' && <Badge variant="danger">Suspended</Badge>}
                        </div>
                      </TableCell>
                      <TableCell>
                        {canEditRole ? (
                          <Select
                            value={m.role}
                            onValueChange={(v) =>
                              changeRole.mutate(
                                { memberId: m.id, role: v as RoleKey },
                                {
                                  onSuccess: () => toast.success(`${m.user.full_name} is now ${ROLE_LABELS[v as RoleKey]}.`),
                                  onError: (e) => toast.error(errorMessage(e)),
                                },
                              )
                            }
                          >
                            <SelectTrigger className="h-8 w-44" aria-label={`Role for ${m.user.full_name}`}>
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {assignable.map((r) => (
                                <SelectItem key={r} value={r}>
                                  {ROLE_LABELS[r]}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        ) : (
                          <RoleBadge role={m.role} />
                        )}
                      </TableCell>
                      <TableCell className="hidden text-muted-foreground md:table-cell">{formatDate(m.created_at)}</TableCell>
                      <TableCell>
                        {can('members.manage') && !isMe && (
                          <ConfirmDialog
                            trigger={
                              <Button variant="ghost" size="icon-sm" aria-label={`Remove ${m.user.full_name}`}>
                                <Trash2 />
                              </Button>
                            }
                            title={`Remove ${m.user.full_name || m.user.email}?`}
                            description={`They lose access to ${ws.organization.name} right away. You can invite them again later.`}
                            confirmLabel="Remove"
                            onConfirm={() =>
                              remove.mutateAsync(m.id).then(
                                () => toast.success(`${m.user.full_name} was removed.`),
                                (e) => {
                                  toast.error(errorMessage(e))
                                  throw e
                                },
                              )
                            }
                          />
                        )}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
            <Pagination page={page} count={members.data!.count} onPage={setPage} />
          </>
        )}
      </Card>

      {can('members.invite') && (
        <Card className="mt-6">
          <CardHeader className="pb-3">
            <CardTitle>Pending invitations</CardTitle>
            <CardDescription>People who haven't accepted yet.</CardDescription>
          </CardHeader>
          {invitations.isLoading ? (
            <div className="p-4">
              <Skeleton className="h-12" />
            </div>
          ) : invitations.isError ? (
            <ErrorState message={errorMessage(invitations.error)} onRetry={() => invitations.refetch()} />
          ) : invitations.data!.results.length === 0 ? (
            <EmptyState icon={MailPlus} title="No pending invitations" className="py-8" />
          ) : (
            <ul className="divide-y border-t">
              {invitations.data!.results.map((inv) => (
                <li key={inv.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{inv.email}</p>
                    <p className="text-xs text-muted-foreground">
                      Sent {timeAgo(inv.created_at)}
                      {inv.invited_by_name ? ` by ${inv.invited_by_name}` : ''} · {inv.is_expired ? 'expired' : `expires ${formatDate(inv.expires_at)}`}
                    </p>
                  </div>
                  <RoleBadge role={inv.role} />
                  <Button
                    variant="ghost"
                    size="sm"
                    loading={inviteAction.isPending && inviteAction.variables?.id === inv.id && inviteAction.variables.action === 'resend'}
                    onClick={() =>
                      inviteAction.mutate(
                        { id: inv.id, action: 'resend' },
                        { onSuccess: () => toast.success(`Sent a new link to ${inv.email}.`), onError: (e) => toast.error(errorMessage(e)) },
                      )
                    }
                  >
                    <RotateCw /> Resend
                  </Button>
                  <ConfirmDialog
                    trigger={
                      <Button variant="ghost" size="sm">
                        <X /> Revoke
                      </Button>
                    }
                    title={`Revoke the invitation for ${inv.email}?`}
                    description="The link in their email stops working."
                    confirmLabel="Revoke"
                    onConfirm={() =>
                      inviteAction.mutateAsync({ id: inv.id, action: 'revoke' }).then(
                        () => toast.success('Invitation revoked.'),
                        (e) => {
                          toast.error(errorMessage(e))
                          throw e
                        },
                      )
                    }
                  />
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

        </TabsContent>
      </Tabs>

      {canInvite && !needsVerify && (
        <InviteDialog orgId={orgId} orgName={ws.organization.name} roles={assignable} open={inviteOpen} onOpenChange={setInviteOpen} />
      )}
    </div>
  )
}
