import { motion } from 'framer-motion'
import { CheckSquare, KanbanSquare, List, Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { KanbanBoard } from '@/components/work/kanban-board'
import { TaskCreateDialog } from '@/components/work/task-create'
import { TaskPanelHost, useTaskPanel } from '@/components/work/task-panel'
import { TaskListView } from '@/components/work/task-views'
import { useProjects, useTasks } from '@/features/projects/api'
import { PRIORITIES, TASK_STATUSES } from '@/features/projects/meta'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'

const ALL = 'all'

export function TasksPage() {
  const { orgId, permissions, isClient, can } = useWorkspaceInfo()
  const [params, setParams] = useSearchParams()
  const scope = params.get('scope') ?? (isClient ? 'all' : 'mine')
  const layout = params.get('layout') ?? 'list'
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('open')
  const [priority, setPriority] = useState(ALL)
  const [project, setProject] = useState(ALL)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search, 250)
  const panel = useTaskPanel()
  const projects = useProjects(orgId, { page_size: 100, ordering: 'name' })

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    next.set(key, value)
    setParams(next, { replace: true })
  }

  const tasks = useTasks(orgId, {
    assignee: scope === 'mine' ? 'me' : undefined,
    search: q || undefined,
    // On the board every column shows, so the status filter only applies to the list.
    status: layout === 'list' && status !== ALL && status !== 'open' ? status : undefined,
    open: layout === 'list' && status === 'open' ? 'true' : undefined,
    priority: priority === ALL ? undefined : priority,
    project: project === ALL ? undefined : project,
    ordering: layout === 'board' ? 'position' : 'due_date',
  })
  const list = tasks.data?.results ?? []
  // Undated tasks sort last in the list.
  const sorted = layout === 'list' ? [...list].sort((a, b) => (a.due_date ?? '9999').localeCompare(b.due_date ?? '9999')) : list
  const canCreate = can('tasks.create') && !isClient

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        title="Tasks"
        description={scope === 'mine' ? 'Work assigned to you, across every project.' : 'Every task you can see.'}
        actions={canCreate && <Button onClick={() => setCreating(true)}><Plus /> New task</Button>}
      />
      <div className="mb-4 flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          {!isClient && (
            <Tabs value={scope} onValueChange={(v) => setParam('scope', v)}>
              <TabsList>
                <TabsTrigger value="mine">Assigned to me</TabsTrigger>
                <TabsTrigger value="all">All tasks</TabsTrigger>
              </TabsList>
            </Tabs>
          )}
          <Tabs value={layout} onValueChange={(v) => setParam('layout', v)}>
            <TabsList>
              <TabsTrigger value="list" aria-label="List"><List className="size-4" /> List</TabsTrigger>
              <TabsTrigger value="board" aria-label="Board"><KanbanSquare className="size-4" /> Board</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
        <div className="flex flex-wrap gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search tasks" className="w-52 pl-8" aria-label="Search tasks" />
          </div>
          {layout === 'list' && (
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger className="w-36" aria-label="Status"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="open">Not done</SelectItem>
                <SelectItem value={ALL}>Any status</SelectItem>
                {TASK_STATUSES.map((s) => <SelectItem key={s.value} value={s.value}>{s.label}</SelectItem>)}
              </SelectContent>
            </Select>
          )}
          <Select value={priority} onValueChange={setPriority}>
            <SelectTrigger className="w-36" aria-label="Priority"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>Any priority</SelectItem>
              {PRIORITIES.map((p) => <SelectItem key={p.value} value={p.value}>{p.label}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={project} onValueChange={setProject}>
            <SelectTrigger className="w-44" aria-label="Project"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>All projects</SelectItem>
              {(projects.data?.results ?? []).map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>

      {tasks.isError ? (
        <Card><ErrorState message={errorMessage(tasks.error)} onRetry={() => tasks.refetch()} /></Card>
      ) : tasks.isLoading ? (
        <Skeleton className="h-96 w-full rounded-xl" />
      ) : sorted.length === 0 && layout === 'list' ? (
        <Card>
          <EmptyState
            icon={CheckSquare}
            title={scope === 'mine' ? 'Nothing assigned to you' : 'No tasks match'}
            description={scope === 'mine' ? 'When someone assigns you a task, it shows up here.' : 'Try clearing a filter.'}
          />
        </Card>
      ) : layout === 'board' ? (
        <KanbanBoard orgId={orgId} tasks={sorted} onOpen={panel.open} showProject />
      ) : (
        <TaskListView tasks={sorted} onOpen={panel.open} showProject />
      )}
      {tasks.data && tasks.data.count > list.length && (
        <p className="mt-3 text-xs text-muted-foreground">Showing the first {list.length} of {tasks.data.count} tasks. Narrow the filters to see the rest.</p>
      )}

      {canCreate && <TaskCreateDialog orgId={orgId} open={creating} onOpenChange={setCreating} onCreated={panel.open} />}
      <TaskPanelHost orgId={orgId} permissions={permissions} isClient={isClient} />
    </motion.div>
  )
}
