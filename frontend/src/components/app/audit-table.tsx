import { History, Search } from 'lucide-react'
import { useState } from 'react'
import type { UseQueryResult } from '@tanstack/react-query'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'
import type { AuditLog, Paginated } from '@/types/api'

/** Readable label for an audit action key like "member.role_changed". */
export function actionLabel(action: string) {
  const [, verb = action] = action.split('.')
  const subject = action.split('.')[0]
  return `${subject.charAt(0).toUpperCase()}${subject.slice(1)} ${verb.replaceAll('_', ' ')}`
}

export function AuditTable({ useData, showOrg = false }: {
  useData: (params: { search?: string; page?: number }) => UseQueryResult<Paginated<AuditLog>>
  showOrg?: boolean
}) {
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const debounced = useDebounced(search)
  const q = useData({ search: debounced || undefined, page })

  return (
    <Card>
      <div className="border-b p-3">
        <div className="relative max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label="Search the audit log"
            placeholder="Search actions or people"
            className="pl-8"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(1)
            }}
          />
        </div>
      </div>
      {q.isLoading ? (
        <div className="space-y-2 p-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10" />
          ))}
        </div>
      ) : q.isError ? (
        <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
      ) : q.data!.results.length === 0 ? (
        <EmptyState icon={History} title="Nothing logged yet" description="Sign-ins, invitations and role changes appear here." />
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead>Action</TableHead>
                <TableHead>By</TableHead>
                {showOrg && <TableHead className="hidden md:table-cell">Workspace</TableHead>}
                <TableHead className="hidden md:table-cell">Target</TableHead>
                <TableHead className="text-right">When</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {q.data!.results.map((log) => (
                <TableRow key={log.id}>
                  <TableCell className="font-medium">{actionLabel(log.action)}</TableCell>
                  <TableCell className="text-muted-foreground">{log.actor_name || log.actor_email || 'System'}</TableCell>
                  {showOrg && <TableCell className="hidden text-muted-foreground md:table-cell">{log.organization_name ?? '—'}</TableCell>}
                  <TableCell className="hidden max-w-56 truncate text-muted-foreground md:table-cell">{log.target_label || '—'}</TableCell>
                  <TableCell className="text-right text-muted-foreground" title={new Date(log.created_at).toLocaleString()}>
                    {timeAgo(log.created_at)}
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
