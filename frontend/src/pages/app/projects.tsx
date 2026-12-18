import { motion } from 'framer-motion'
import { AlertCircle, FolderKanban, Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Assignee, DueDate, Progress, ProjectDot, ProjectStatusBadge } from '@/components/work/bits'
import { ProjectFormDialog } from '@/components/work/project-form'
import { useProjects } from '@/features/projects/api'
import { PROJECT_STATUSES } from '@/features/projects/meta'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { useDebounced } from '@/hooks/use-debounced'
import type { Project } from '@/types/work'

const ALL = 'all'
const PAGE_SIZE = 24

export function ProjectsPage() {
  const { orgId, can, isClient, workspace } = useWorkspaceInfo()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState(ALL)
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search, 250)
  const projects = useProjects(orgId, {
    search: q || undefined,
    status: status === ALL ? undefined : status,
    page,
    page_size: PAGE_SIZE,
    ordering: '-created_at',
  })
  const canCreate = can('projects.create') && !isClient
  const filtered = !!q || status !== ALL

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        title="Projects"
        description={isClient ? 'The projects you work on with this team.' : 'Every project you can see in this workspace.'}
        actions={canCreate && <Button onClick={() => setCreating(true)}><Plus /> New project</Button>}
      />

      <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <div className="relative sm:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            placeholder="Search by name, key or client"
            className="pl-8"
            aria-label="Search projects"
          />
        </div>
        <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
          <SelectTrigger className="sm:w-44" aria-label="Filter by status"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>All statuses</SelectItem>
            {PROJECT_STATUSES.map((s) => <SelectItem key={s.value} value={s.value}>{s.label}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>

      {projects.isError ? (
        <Card><ErrorState onRetry={() => projects.refetch()} /></Card>
      ) : projects.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-44 rounded-xl" />)}
        </div>
      ) : projects.data!.results.length === 0 ? (
        <Card>
          <EmptyState
            icon={FolderKanban}
            title={filtered ? 'No projects match' : 'No projects yet'}
            description={
              filtered
                ? 'Try another search or status.'
                : canCreate
                  ? 'Create your first project to plan milestones and tasks.'
                  : 'Projects you are added to will show up here.'
            }
            action={!filtered && canCreate && <Button onClick={() => setCreating(true)}><Plus /> New project</Button>}
          />
        </Card>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {projects.data!.results.map((p) => <ProjectCard key={p.id} project={p} />)}
          </div>
          <div className="mt-4">
            <Pagination page={page} count={projects.data!.count} pageSize={PAGE_SIZE} onPage={setPage} />
          </div>
        </>
      )}

      {canCreate && (
        <ProjectFormDialog
          orgId={orgId}
          open={creating}
          onOpenChange={setCreating}
          canSeeClients={can('clients.view')}
          currency={workspace.organization.currency}
        />
      )}
    </motion.div>
  )
}

export function ProjectCard({ project: p }: { project: Project }) {
  return (
    <Link to={`/app/projects/${p.id}`} className="group block rounded-xl focus-visible:ring-[3px] focus-visible:ring-ring/40 focus-visible:outline-none">
      <Card className="h-full transition-shadow group-hover:shadow-md">
        <CardContent className="flex h-full flex-col gap-3">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="flex items-center gap-2 font-semibold">
                <ProjectDot color={p.color} />
                <span className="truncate">{p.name}</span>
              </p>
              <p className="mt-0.5 truncate text-xs text-muted-foreground">
                <span className="font-mono">{p.key}</span>
                {p.client && <> · {p.client.name}</>}
              </p>
            </div>
            <ProjectStatusBadge status={p.status} />
          </div>
          {p.description && <p className="line-clamp-2 text-sm text-muted-foreground">{p.description}</p>}
          <div className="mt-auto space-y-2">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>{p.done_count} of {p.task_count} tasks done</span>
              <span className="font-medium text-foreground">{p.progress}%</span>
            </div>
            <Progress value={p.progress} color={p.color} />
            <div className="flex items-center justify-between pt-1">
              <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
                <Assignee user={p.lead} />
                {p.lead?.full_name ?? 'No lead'}
              </span>
              <span className="inline-flex items-center gap-2">
                {p.overdue_count > 0 && (
                  <span className="inline-flex items-center gap-1 text-xs font-medium text-destructive">
                    <AlertCircle className="size-3" /> {p.overdue_count} overdue
                  </span>
                )}
                <DueDate date={p.due_date} done={p.status === 'completed'} />
              </span>
            </div>
          </div>
        </CardContent>
      </Card>
    </Link>
  )
}
