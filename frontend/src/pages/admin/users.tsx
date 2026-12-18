import { Search, Users } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useAdminUsers, useSetUserActive } from '@/features/admin/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { formatDate, timeAgo } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'

export function AdminUsersPage() {
  const me = useAuthStore((s) => s.user)!
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const debounced = useDebounced(search)
  const q = useAdminUsers({ search: debounced || undefined, page, ordering: '-date_joined' })
  const setActive = useSetUserActive()

  return (
    <Card>
      <div className="border-b p-3">
        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input aria-label="Search users" placeholder="Search by name or email" className="pl-8" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
        </div>
      </div>
      {q.isLoading ? (
        <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div>
      ) : q.isError ? (
        <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
      ) : q.data!.results.length === 0 ? (
        <EmptyState icon={Users} title="No users match" />
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>User</TableHead>
                <TableHead className="hidden md:table-cell">Workspaces</TableHead>
                <TableHead className="hidden md:table-cell">Joined</TableHead>
                <TableHead className="hidden lg:table-cell">Last sign-in</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-28"><span className="sr-only">Actions</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data!.results.map((u) => (
                <TableRow key={u.id}>
                  <TableCell>
                    <div className="flex items-center gap-3">
                      <UserAvatar name={u.full_name || u.email} />
                      <div className="min-w-0">
                        <p className="truncate font-medium">{u.full_name || '—'} {u.is_superuser && <Badge className="ml-1">Super admin</Badge>}</p>
                        <p className="truncate text-xs text-muted-foreground">{u.email}</p>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell className="hidden tabular-nums md:table-cell">{u.workspace_count}</TableCell>
                  <TableCell className="hidden text-muted-foreground md:table-cell">{formatDate(u.date_joined)}</TableCell>
                  <TableCell className="hidden text-muted-foreground lg:table-cell">{u.last_login ? timeAgo(u.last_login) : 'Never'}</TableCell>
                  <TableCell>
                    {!u.is_active ? <Badge variant="danger">Deactivated</Badge> : u.email_verified_at ? <Badge variant="success">Active</Badge> : <Badge variant="warning">Unverified</Badge>}
                  </TableCell>
                  <TableCell className="text-right">
                    {u.id !== me.id &&
                      (u.is_active ? (
                        <ConfirmDialog
                          trigger={<Button variant="ghost" size="sm">Deactivate</Button>}
                          title={`Deactivate ${u.email}?`}
                          description="They're signed out and can't sign in until you reactivate them. Their data stays."
                          confirmLabel="Deactivate"
                          onConfirm={() =>
                            setActive.mutateAsync({ id: u.id, active: false }).then(
                              () => toast.success(`${u.email} was deactivated.`),
                              (e) => { toast.error(errorMessage(e)); throw e },
                            )
                          }
                        />
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          loading={setActive.isPending && setActive.variables?.id === u.id}
                          onClick={() => setActive.mutate({ id: u.id, active: true }, { onSuccess: () => toast.success(`${u.email} can sign in again.`), onError: (e) => toast.error(errorMessage(e)) })}
                        >
                          Reactivate
                        </Button>
                      ))}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Pagination page={page} count={q.data!.count} onPage={setPage} />
        </>
      )}
    </Card>
  )
}
