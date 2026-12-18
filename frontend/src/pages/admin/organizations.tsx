import { Building2, Search } from 'lucide-react'
import { useState } from 'react'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useAdminOrgs } from '@/features/admin/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { formatDate } from '@/lib/utils'

export function AdminOrganizationsPage() {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const debounced = useDebounced(search)
  const q = useAdminOrgs({ search: debounced || undefined, page, ordering: '-created_at' })

  return (
    <Card>
      <div className="border-b p-3">
        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input aria-label="Search workspaces" placeholder="Search by name" className="pl-8" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
        </div>
      </div>
      {q.isLoading ? (
        <div className="space-y-2 p-4">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : q.isError ? (
        <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
      ) : q.data!.results.length === 0 ? (
        <EmptyState icon={Building2} title="No workspaces match" />
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Workspace</TableHead>
                <TableHead>Plan</TableHead>
                <TableHead className="hidden md:table-cell">Members</TableHead>
                <TableHead className="hidden md:table-cell">Owner</TableHead>
                <TableHead className="hidden lg:table-cell">Created</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data!.results.map((o) => (
                <TableRow key={o.id}>
                  <TableCell>
                    <p className="font-medium">{o.name} {o.deleted_at && <Badge variant="danger" className="ml-1">Deleted</Badge>}</p>
                    <p className="text-xs text-muted-foreground">{o.kind === 'freelancer' ? 'Freelancer' : 'Company'} · {o.slug}</p>
                  </TableCell>
                  <TableCell><Badge variant="neutral" className="capitalize">{o.plan}</Badge></TableCell>
                  <TableCell className="hidden tabular-nums md:table-cell">{o.member_count}</TableCell>
                  <TableCell className="hidden text-muted-foreground md:table-cell">{o.owner_email ?? '—'}</TableCell>
                  <TableCell className="hidden text-muted-foreground lg:table-cell">{formatDate(o.created_at)}</TableCell>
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
