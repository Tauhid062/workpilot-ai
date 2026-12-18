import { motion } from 'framer-motion'
import {
  ArrowLeft,
  CalendarDays,
  Check,
  Diamond,
  GanttChart,
  History,
  KanbanSquare,
  LayoutDashboard,
  List,
  MoreHorizontal,
  Pencil,
  Plus,
  Search,
  Trash2,
  UserMinus,
  Users,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { DevActivityCard } from '@/components/integrations/dev-activity-card'
import { ActivityFeed } from '@/components/work/activity-feed'
import { Assignee, DueDate, PriorityIcon, Progress, ProjectDot, ProjectStatusBadge } from '@/components/work/bits'
import { KanbanBoard } from '@/components/work/kanban-board'
import { ProjectFormDialog } from '@/components/work/project-form'
import { TaskCreateDialog } from '@/components/work/task-create'
import { TaskPanelHost, useTaskPanel } from '@/components/work/task-panel'
import { CalendarView, TaskListView, TimelineView } from '@/components/work/task-views'
import {
  useDeleteMilestone,
  useDeleteProject,
  useMilestones,
  useProject,
  useProjectActivity,
  useProjectMemberActions,
  useProjectMembers,
  useSaveMilestone,
  useTasks,
  useTeamOptions,
} from '@/features/projects/api'
import { TASK_STATUSES } from '@/features/projects/meta'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { formatDay } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'
import type { Milestone, Project, Task, TaskStatus } from '@/types/work'

const VIEWS = [
  { value: 'overview', label: 'Overview', icon: LayoutDashboard },
  { value: 'board', label: 'Board', icon: KanbanSquare },
  { value: 'list', label: 'List', icon: List },
  { value: 'timeline', label: 'Timeline', icon: GanttChart },
  { value: 'calendar', label: 'Calendar', icon: CalendarDays },
  { value: 'milestones', label: 'Milestones', icon: Diamond },
  { value: 'team', label: 'Team', icon: Users },
  { value: 'activity', label: 'Activity', icon: History },
] as const

export function ProjectDetailPage() {
  const { projectId = '' } = useParams()
  const { orgId, permissions, isClient } = useWorkspaceInfo()
  const project = useProject(orgId, projectId)

  if (project.isError) {
    return (
      <Card className="mt-6">
        <ErrorState message={errorMessage(project.error)} onRetry={() => project.refetch()} />
        <div className="pb-6 text-center">
          <Button variant="link" asChild><Link to="/app/projects">Back to projects</Link></Button>
        </div>
      </Card>
    )
  }
  if (project.isLoading || !project.data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-80 w-full" />
      </div>
    )
  }
  return (
    <>
      <ProjectWorkspace project={project.data} />
      <TaskPanelHost orgId={orgId} permissions={permissions} isClient={isClient} />
    </>
  )
}

function ProjectWorkspace({ project: p }: { project: Project }) {
  const { orgId, can, isClient, workspace } = useWorkspaceInfo()
  const me = useAuthStore((s) => s.user)!
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const view = params.get('view') ?? 'board'
  const panel = useTaskPanel()
  const [search, setSearch] = useState('')
  const [mine, setMine] = useState(false)
  const [editing, setEditing] = useState(false)
  const [newTask, setNewTask] = useState<{ status?: TaskStatus; dueDate?: string } | null>(null)
  const deleteProject = useDeleteProject(orgId)

  const tasks = useTasks(orgId, { project: p.id, assignee: mine ? 'me' : undefined, ordering: 'position' })
  const milestones = useMilestones(orgId, { project: p.id, ordering: 'position' })
  const canCreateTask = can('tasks.create') && !isClient
  const shown = useMemo(() => {
    const list = tasks.data?.results ?? []
    const q = search.trim().toLowerCase()
    return q ? list.filter((t) => t.title.toLowerCase().includes(q) || t.code.toLowerCase().includes(q)) : list
  }, [tasks.data, search])

  const setView = (v: string) => {
    const next = new URLSearchParams(params)
    next.set('view', v)
    setParams(next, { replace: true })
  }
  const taskViews = ['board', 'list', 'timeline', 'calendar']

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <Link to="/app/projects" className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" /> Projects
      </Link>
      <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h1 className="flex items-center gap-2.5 text-xl font-semibold tracking-tight sm:text-2xl">
            <ProjectDot color={p.color} className="size-3.5" />
            <span className="truncate">{p.name}</span>
            <ProjectStatusBadge status={p.status} />
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            <span className="font-mono">{p.key}</span>
            {p.client && <> · {p.client.name}</>}
            {p.due_date && <> · due {formatDay(p.due_date, { month: 'short', day: 'numeric', year: 'numeric' })}</>}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {canCreateTask && <Button onClick={() => setNewTask({})}><Plus /> New task</Button>}
          {p.can_manage && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" aria-label="Project actions"><MoreHorizontal /></Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setEditing(true)}><Pencil /> Edit project</DropdownMenuItem>
                {can('projects.manage') && (
                  <ConfirmDialog
                    trigger={
                      <DropdownMenuItem onSelect={(e) => e.preventDefault()} className="text-destructive focus:text-destructive">
                        <Trash2 /> Delete project
                      </DropdownMenuItem>
                    }
                    title={`Delete ${p.name}?`}
                    description="The project and its tasks will be removed from every view. An admin can restore it from the database for a short time."
                    confirmLabel="Delete project"
                    onConfirm={async () => {
                      try {
                        await deleteProject.mutateAsync(p.id)
                        toast.success('Project deleted')
                        navigate('/app/projects')
                      } catch (e) {
                        toast.error(errorMessage(e))
                        throw e
                      }
                    }}
                  />
                )}
              </DropdownMenuContent>
            </DropdownMenu>
          )}
        </div>
      </div>

      <Tabs value={view} onValueChange={setView}>
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <TabsList className="max-w-full overflow-x-auto">
            {VIEWS.filter((v) => !(isClient && v.value === 'team')).map((v) => (
              <TabsTrigger key={v.value} value={v.value}>
                <v.icon className="size-4" /> {v.label}
              </TabsTrigger>
            ))}
          </TabsList>
          {taskViews.includes(view) && (
            <div className="flex items-center gap-3">
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Filter tasks" className="h-9 w-48 pl-8" aria-label="Filter tasks" />
              </div>
              {!isClient && (
                <label className="flex items-center gap-2 text-sm whitespace-nowrap">
                  <Checkbox checked={mine} onCheckedChange={(c) => setMine(c === true)} /> Only mine
                </label>
              )}
            </div>
          )}
        </div>

        {taskViews.includes(view) && tasks.isError && (
          <Card><ErrorState message={errorMessage(tasks.error)} onRetry={() => tasks.refetch()} /></Card>
        )}
        {taskViews.includes(view) && tasks.isLoading && <Skeleton className="h-96 w-full rounded-xl" />}

        <TabsContent value="overview"><Overview project={p} tasks={tasks.data?.results ?? []} milestones={milestones.data?.results ?? []} onOpen={panel.open} meId={me.id} /></TabsContent>
        {tasks.data && (
          <>
            <TabsContent value="board">
              <KanbanBoard orgId={orgId} tasks={shown} onOpen={panel.open} onAdd={canCreateTask ? (status) => setNewTask({ status }) : undefined} />
            </TabsContent>
            <TabsContent value="list">
              {shown.length ? <TaskListView tasks={shown} onOpen={panel.open} /> : <NoTasks canCreate={canCreateTask} onCreate={() => setNewTask({})} />}
            </TabsContent>
            <TabsContent value="timeline">
              {shown.length ? <TimelineView tasks={shown} milestones={milestones.data?.results} onOpen={panel.open} /> : <NoTasks canCreate={canCreateTask} onCreate={() => setNewTask({})} />}
            </TabsContent>
            <TabsContent value="calendar">
              <CalendarView tasks={shown} onOpen={panel.open} onAdd={canCreateTask ? (day) => setNewTask({ dueDate: day }) : undefined} />
            </TabsContent>
          </>
        )}
        <TabsContent value="milestones">
          <MilestonesTab project={p} milestones={milestones.data?.results} loading={milestones.isLoading} canManage={can('milestones.manage') && !isClient} />
        </TabsContent>
        {!isClient && <TabsContent value="team"><TeamTab project={p} /></TabsContent>}
        <TabsContent value="activity"><ActivityTab projectId={p.id} onOpenTask={panel.open} /></TabsContent>
      </Tabs>

      {canCreateTask && (
        <TaskCreateDialog
          orgId={orgId}
          open={!!newTask}
          onOpenChange={(o) => !o && setNewTask(null)}
          projectId={p.id}
          status={newTask?.status}
          dueDate={newTask?.dueDate}
          onCreated={panel.open}
        />
      )}
      {p.can_manage && (
        <ProjectFormDialog
          orgId={orgId}
          project={p}
          open={editing}
          onOpenChange={setEditing}
          canSeeClients={can('clients.view')}
          currency={workspace.organization.currency}
        />
      )}
    </motion.div>
  )
}

function NoTasks({ canCreate, onCreate }: { canCreate: boolean; onCreate: () => void }) {
  return (
    <Card>
      <EmptyState
        icon={KanbanSquare}
        title="No tasks here"
        description={canCreate ? 'Add a task, or clear the filter above.' : 'Tasks on this project will show up here.'}
        action={canCreate && <Button onClick={onCreate}><Plus /> New task</Button>}
      />
    </Card>
  )
}

// --- overview ------------------------------------------------------------------
function Overview({ project: p, tasks, milestones, onOpen, meId }: { project: Project; tasks: Task[]; milestones: Milestone[]; onOpen: (id: string) => void; meId: string }) {
  const counts = TASK_STATUSES.map((s) => ({ ...s, count: tasks.filter((t) => t.status === s.value).length }))
  const nextMilestone = milestones.find((m) => m.status === 'open')
  const myOpen = tasks.filter((t) => t.assignee?.id === meId && t.status !== 'done').slice(0, 6)
  const overdue = tasks.filter((t) => t.is_overdue).slice(0, 6)
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader><CardTitle>About</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <p className="text-sm whitespace-pre-wrap text-muted-foreground">{p.description || 'No description yet.'}</p>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-4">
            <div><dt className="text-xs text-muted-foreground">Lead</dt><dd className="mt-1 flex items-center gap-2"><Assignee user={p.lead} />{p.lead?.full_name ?? 'None'}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Start</dt><dd className="mt-1">{formatDay(p.start_date) || 'Not set'}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Due</dt><dd className="mt-1">{formatDay(p.due_date) || 'Not set'}</dd></div>
            {p.budget != null && (
              <div><dt className="text-xs text-muted-foreground">Budget</dt><dd className="mt-1">{p.budget ? new Intl.NumberFormat(undefined, { style: 'currency', currency: p.currency, maximumFractionDigits: 0 }).format(Number(p.budget)) : 'Not set'}</dd></div>
            )}
          </dl>
          <div>
            <div className="mb-1.5 flex justify-between text-xs text-muted-foreground"><span>{p.done_count} of {p.task_count} tasks done</span><span className="font-medium text-foreground">{p.progress}%</span></div>
            <Progress value={p.progress} color={p.color} />
          </div>
          <div className="flex flex-wrap gap-2">
            {counts.map((c) => (
              <span key={c.value} className="inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs">
                <span className={`size-2 rounded-full ${c.dot}`} />{c.label} <span className="font-semibold">{c.count}</span>
              </span>
            ))}
          </div>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Next milestone</CardTitle></CardHeader>
        <CardContent>
          {nextMilestone ? (
            <div className="space-y-2">
              <p className="font-medium">{nextMilestone.title}</p>
              <DueDate date={nextMilestone.due_date} />
              <Progress value={nextMilestone.task_count ? Math.round((nextMilestone.done_count / nextMilestone.task_count) * 100) : 0} />
              <p className="text-xs text-muted-foreground">{nextMilestone.done_count} of {nextMilestone.task_count} tasks done</p>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No open milestones.</p>
          )}
        </CardContent>
      </Card>
      <TaskMiniList title="Assigned to you" tasks={myOpen} onOpen={onOpen} empty="Nothing open is assigned to you here." />
      <TaskMiniList title="Overdue" tasks={overdue} onOpen={onOpen} empty="Nothing is overdue." />
    </div>
  )
}

function TaskMiniList({ title, tasks, onOpen, empty }: { title: string; tasks: Task[]; onOpen: (id: string) => void; empty: string }) {
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent>
        {tasks.length === 0 ? (
          <p className="text-sm text-muted-foreground">{empty}</p>
        ) : (
          <ul className="space-y-1">
            {tasks.map((t) => (
              <li key={t.id}>
                <button type="button" onClick={() => onOpen(t.id)} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent">
                  <PriorityIcon priority={t.priority} />
                  <span className="min-w-0 flex-1 truncate">{t.title}</span>
                  <DueDate date={t.due_date} done={t.status === 'done'} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

// --- milestones ----------------------------------------------------------------
function MilestonesTab({ project, milestones, loading, canManage }: { project: Project; milestones?: Milestone[]; loading: boolean; canManage: boolean }) {
  const { orgId } = useWorkspaceInfo()
  const save = useSaveMilestone(orgId)
  const remove = useDeleteMilestone(orgId)
  const [editing, setEditing] = useState<Milestone | 'new' | null>(null)
  if (loading) return <Skeleton className="h-48 w-full rounded-xl" />
  const list = milestones ?? []
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Milestones</CardTitle>
        {canManage && <Button size="sm" onClick={() => setEditing('new')}><Plus /> Add milestone</Button>}
      </CardHeader>
      <CardContent>
        {list.length === 0 ? (
          <EmptyState icon={Diamond} title="No milestones yet" description="Milestones group tasks into the steps you deliver." className="py-8" />
        ) : (
          <ul className="divide-y">
            {list.map((m) => {
              const pct = m.task_count ? Math.round((m.done_count / m.task_count) * 100) : 0
              return (
                <li key={m.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center">
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    {canManage ? (
                      <Checkbox
                        checked={m.status === 'done'}
                        aria-label={m.status === 'done' ? `Reopen ${m.title}` : `Mark ${m.title} done`}
                        onCheckedChange={(c) =>
                          save.mutate({ id: m.id, body: { status: c === true ? 'done' : 'open' } }, { onError: (e) => toast.error(errorMessage(e)) })
                        }
                      />
                    ) : (
                      <Diamond className={m.status === 'done' ? 'size-4 fill-success text-success' : 'size-4 text-muted-foreground'} />
                    )}
                    <div className="min-w-0">
                      <p className={m.status === 'done' ? 'font-medium text-muted-foreground line-through' : 'font-medium'}>{m.title}</p>
                      {m.description && <p className="truncate text-xs text-muted-foreground">{m.description}</p>}
                    </div>
                  </div>
                  <div className="flex items-center gap-4 sm:w-72">
                    <div className="flex-1">
                      <Progress value={pct} color={project.color} />
                      <p className="mt-1 text-xs text-muted-foreground">{m.done_count}/{m.task_count} tasks</p>
                    </div>
                    <DueDate date={m.due_date} done={m.status === 'done'} />
                    {canManage && (
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={`Actions for ${m.title}`}><MoreHorizontal /></Button></DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onSelect={() => setEditing(m)}><Pencil /> Edit</DropdownMenuItem>
                          <ConfirmDialog
                            trigger={<DropdownMenuItem onSelect={(e) => e.preventDefault()} className="text-destructive focus:text-destructive"><Trash2 /> Delete</DropdownMenuItem>}
                            title={`Delete “${m.title}”?`}
                            description="Its tasks stay on the project without a milestone."
                            confirmLabel="Delete milestone"
                            onConfirm={async () => {
                              try {
                                await remove.mutateAsync(m.id)
                                toast.success('Milestone deleted')
                              } catch (e) {
                                toast.error(errorMessage(e))
                                throw e
                              }
                            }}
                          />
                        </DropdownMenuContent>
                      </DropdownMenu>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </CardContent>
      {canManage && editing && (
        <MilestoneDialog
          projectId={project.id}
          milestone={editing === 'new' ? undefined : editing}
          onClose={() => setEditing(null)}
        />
      )}
    </Card>
  )
}

function MilestoneDialog({ projectId, milestone, onClose }: { projectId: string; milestone?: Milestone; onClose: () => void }) {
  const { orgId } = useWorkspaceInfo()
  const save = useSaveMilestone(orgId)
  const [title, setTitle] = useState(milestone?.title ?? '')
  const [description, setDescription] = useState(milestone?.description ?? '')
  const [start, setStart] = useState(milestone?.start_date ?? '')
  const [due, setDue] = useState(milestone?.due_date ?? '')
  const [error, setError] = useState<string>()
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return setError('Give the milestone a title.')
    if (start && due && due < start) return setError('The due date must be on or after the start date.')
    save.mutate(
      {
        id: milestone?.id,
        body: { ...(milestone ? {} : { project: projectId }), title: title.trim(), description, start_date: start || null, due_date: due || null },
      },
      {
        onSuccess: () => {
          toast.success(milestone ? 'Milestone saved' : 'Milestone added')
          onClose()
        },
        onError: (err) => setError(errorMessage(err)),
      },
    )
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent aria-describedby={undefined}>
        <DialogHeader><DialogTitle>{milestone ? 'Edit milestone' : 'Add milestone'}</DialogTitle></DialogHeader>
        <form onSubmit={submit} className="grid gap-4" noValidate>
          <FormField id="ms-title" label="Title" error={error}>
            <Input id="ms-title" value={title} onChange={(e) => setTitle(e.target.value)} autoFocus maxLength={200} />
          </FormField>
          <FormField id="ms-desc" label="Description">
            <Textarea id="ms-desc" value={description} onChange={(e) => setDescription(e.target.value)} rows={3} />
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="ms-start" label="Start"><Input id="ms-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></FormField>
            <FormField id="ms-due" label="Due"><Input id="ms-due" type="date" value={due} onChange={(e) => setDue(e.target.value)} /></FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={save.isPending}>{milestone ? 'Save' : 'Add milestone'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

// --- team ----------------------------------------------------------------------
function TeamTab({ project }: { project: Project }) {
  const { orgId } = useWorkspaceInfo()
  const members = useProjectMembers(orgId, project.id)
  const options = useTeamOptions(orgId, project.can_manage)
  const actions = useProjectMemberActions(orgId, project.id)
  const [pick, setPick] = useState('')
  const memberIds = new Set((members.data ?? []).map((m) => m.user.id))
  const addable = (options.data ?? []).filter((m) => !memberIds.has(m.user.id))

  if (members.isError) return <Card><ErrorState onRetry={() => members.refetch()} /></Card>
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <CardTitle>Project team</CardTitle>
        {project.can_manage && (
          <div className="flex gap-2">
            <Select value={pick} onValueChange={setPick}>
              <SelectTrigger className="w-56" aria-label="Choose a teammate"><SelectValue placeholder={addable.length ? 'Add a teammate' : 'Everyone is on it'} /></SelectTrigger>
              <SelectContent>
                {addable.map((m) => <SelectItem key={m.user.id} value={m.user.id}>{m.user.full_name}</SelectItem>)}
              </SelectContent>
            </Select>
            <Button
              disabled={!pick}
              loading={actions.add.isPending}
              onClick={() =>
                actions.add.mutate({ user: pick }, {
                  onSuccess: () => { setPick(''); toast.success('Added to the project') },
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Add
            </Button>
          </div>
        )}
      </CardHeader>
      <CardContent>
        {members.isLoading ? (
          <Skeleton className="h-32 w-full" />
        ) : (
          <ul className="divide-y">
            {(members.data ?? []).map((m) => (
              <li key={m.id} className="flex items-center gap-3 py-2.5">
                <UserAvatar name={m.user.full_name} src={m.user.avatar_url || undefined} className="size-8" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{m.user.full_name}</p>
                  <p className="truncate text-xs text-muted-foreground">{m.user.job_title || m.user.email}</p>
                </div>
                {m.role === 'lead' && <Badge variant="info">Lead</Badge>}
                {project.can_manage && m.role !== 'lead' && (
                  <ConfirmDialog
                    trigger={<Button variant="ghost" size="icon-sm" aria-label={`Remove ${m.user.full_name}`}><UserMinus /></Button>}
                    title={`Remove ${m.user.full_name}?`}
                    description="They keep their assigned tasks but lose access to this project unless they have workspace-wide access."
                    confirmLabel="Remove"
                    onConfirm={async () => {
                      try {
                        await actions.remove.mutateAsync(m.user.id)
                        toast.success('Removed from the project')
                      } catch (e) {
                        toast.error(errorMessage(e))
                        throw e
                      }
                    }}
                  />
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

// --- activity ------------------------------------------------------------------
function ActivityTab({ projectId, onOpenTask }: { projectId: string; onOpenTask: (id: string) => void }) {
  const { orgId, isClient, can } = useWorkspaceInfo()
  const [page, setPage] = useState(1)
  const activity = useProjectActivity(orgId, projectId, page)
  return (
    <>
    {!isClient && <DevActivityCard orgId={orgId} projectId={projectId} canManage={can('integrations.manage')} onOpenTask={onOpenTask} />}
    <Card>
      <CardHeader><CardTitle className="flex items-center gap-2"><Check className="size-4 text-muted-foreground" /> Project history</CardTitle></CardHeader>
      <CardContent>
        {activity.isError ? (
          <ErrorState onRetry={() => activity.refetch()} />
        ) : activity.isLoading ? (
          <Skeleton className="h-48 w-full" />
        ) : (
          <ActivityFeed items={activity.data!.results} onOpenTask={onOpenTask} />
        )}
      </CardContent>
      {activity.data && <Pagination page={page} count={activity.data.count} onPage={setPage} />}
    </Card>
    </>
  )
}
