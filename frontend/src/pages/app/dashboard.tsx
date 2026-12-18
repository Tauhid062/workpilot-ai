import { motion } from 'framer-motion'
import { AlertCircle, ArrowRight, Check, CheckCircle2, CircleDashed, Diamond, FolderKanban, ListTodo, Plus, Users, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { PageHeader } from '@/components/app/page-header'
import { RoleBadge } from '@/components/app/role-badge'
import { ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { ActivityFeed } from '@/components/work/activity-feed'
import { DueDate, PriorityIcon, Progress, ProjectDot } from '@/components/work/bits'
import { TaskPanelHost, useTaskPanel } from '@/components/work/task-panel'
import { useDashboard } from '@/features/projects/api'
import { TASK_STATUSES } from '@/features/projects/meta'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { formatDay } from '@/lib/dates'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import type { Dashboard } from '@/types/work'
import { PortalPage } from './portal'
import { WorkloadTable } from './workload'

function greeting() {
  const h = new Date().getHours()
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening'
}

/** The workspace home: clients get their portal, everyone else a dashboard for their role. */
export function HomePage() {
  const { isClient } = useWorkspaceInfo()
  return isClient ? <PortalPage /> : <DashboardPage />
}

export function DashboardPage() {
  const user = useAuthStore((s) => s.user)!
  const { workspace: ws, orgId, permissions, isClient, can } = useWorkspaceInfo()
  const dash = useDashboard(orgId)
  const panel = useTaskPanel()

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        title={`${greeting()}, ${user.full_name.split(' ')[0]}`}
        description={<span className="inline-flex flex-wrap items-center gap-2">{ws.organization.name} <RoleBadge role={ws.role} /></span>}
        actions={
          can('projects.create') && (
            <Button asChild variant="outline"><Link to="/app/projects"><Plus /> New project</Link></Button>
          )
        }
      />
      <GettingStarted />
      {dash.isError ? (
        <Card><ErrorState message={errorMessage(dash.error)} onRetry={() => dash.refetch()} /></Card>
      ) : dash.isLoading || !dash.data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>
      ) : (
        <DashboardBody data={dash.data} onOpenTask={panel.open} />
      )}
      <TaskPanelHost orgId={orgId} permissions={permissions} isClient={isClient} />
    </motion.div>
  )
}

function Stat({ icon: Icon, label, value, hint, tone }: { icon: LucideIcon; label: string; value: ReactNode; hint?: string; tone?: 'danger' }) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3">
        <span className={cn('flex size-9 items-center justify-center rounded-lg', tone === 'danger' ? 'bg-destructive-soft text-destructive' : 'bg-primary-soft text-primary-soft-foreground')}>
          <Icon className="size-4" />
        </span>
        <div className="min-w-0">
          <p className="text-[13px] text-muted-foreground">{label}</p>
          <div className="mt-0.5 text-xl font-semibold tabular-nums">{value}</div>
          {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
        </div>
      </CardContent>
    </Card>
  )
}

function DashboardBody({ data, onOpenTask }: { data: Dashboard; onOpenTask: (id: string) => void }) {
  const s = data.stats
  const totalTasks = data.status_breakdown.reduce((n, b) => n + b.count, 0)
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat icon={FolderKanban} label="Active projects" value={s.active_projects} hint={`${s.total_projects} in total`} />
        <Stat icon={ListTodo} label="Your open tasks" value={s.my_open_tasks} hint={`${s.open_tasks} open across your projects`} />
        <Stat icon={AlertCircle} label="Overdue" value={s.overdue_tasks} hint={s.my_overdue_tasks ? `${s.my_overdue_tasks} of them are yours` : 'None of them are yours'} tone={s.overdue_tasks ? 'danger' : undefined} />
        {s.active_clients !== undefined ? (
          <Stat icon={Users} label="Active clients" value={s.active_clients} hint={`${s.completed_this_week} tasks done this week`} />
        ) : (
          <Stat icon={CheckCircle2} label="Done this week" value={s.completed_this_week} hint={`${s.due_this_week} due this week`} />
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Tasks created and completed</CardTitle>
            <CardDescription>Weekly, for the last 8 weeks</CardDescription>
          </CardHeader>
          <CardContent><TrendChart data={data.completion_trend} /></CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Where tasks stand</CardTitle>
            <CardDescription>{totalTasks} tasks in your projects</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-3">
              {TASK_STATUSES.map((st) => {
                const count = data.status_breakdown.find((b) => b.status === st.value)?.count ?? 0
                const pct = totalTasks ? Math.round((count / totalTasks) * 100) : 0
                return (
                  <li key={st.value}>
                    <div className="mb-1 flex items-center justify-between text-sm">
                      <span className="inline-flex items-center gap-2"><span className={cn('size-2 rounded-full', st.dot)} />{st.label}</span>
                      <span className="tabular-nums text-muted-foreground">{count}</span>
                    </div>
                    <Progress value={pct} />
                  </li>
                )
              })}
            </ul>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Your next tasks</CardTitle>
            <Button variant="ghost" size="sm" asChild><Link to="/app/tasks">All tasks <ArrowRight /></Link></Button>
          </CardHeader>
          <CardContent>
            {data.my_tasks.length === 0 ? (
              <p className="text-sm text-muted-foreground">Nothing open is assigned to you.</p>
            ) : (
              <ul className="divide-y">
                {data.my_tasks.map((t) => (
                  <li key={t.id}>
                    <button type="button" onClick={() => onOpenTask(t.id)} className="flex w-full items-center gap-3 px-1 py-2.5 text-left hover:bg-accent/60">
                      <PriorityIcon priority={t.priority} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium">{t.title}</span>
                        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><ProjectDot color={t.project.color} className="size-2" />{t.project.name} · {t.code}</span>
                      </span>
                      <DueDate date={t.due_date} done={t.status === 'done'} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Upcoming milestones</CardTitle></CardHeader>
          <CardContent>
            {data.upcoming_milestones.length === 0 ? (
              <p className="text-sm text-muted-foreground">No open milestones.</p>
            ) : (
              <ul className="space-y-3">
                {data.upcoming_milestones.map((m) => (
                  <li key={m.id}>
                    <Link to={`/app/projects/${m.project.id}?view=milestones`} className="flex items-start gap-2.5 rounded-md hover:bg-accent/60">
                      <Diamond className="mt-0.5 size-4 shrink-0 text-warning" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium">{m.title}</span>
                        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><ProjectDot color={m.project.color} className="size-2" />{m.project.name}</span>
                      </span>
                      <DueDate date={m.due_date} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Projects</CardTitle>
            <Button variant="ghost" size="sm" asChild><Link to="/app/projects">All projects <ArrowRight /></Link></Button>
          </CardHeader>
          <CardContent>
            {data.projects.length === 0 ? (
              <p className="text-sm text-muted-foreground">No active projects.</p>
            ) : (
              <ul className="space-y-3">
                {data.projects.map((p) => (
                  <li key={p.id}>
                    <Link to={`/app/projects/${p.id}`} className="block rounded-md px-1 py-1 hover:bg-accent/60">
                      <div className="mb-1.5 flex items-center justify-between gap-3 text-sm">
                        <span className="flex min-w-0 items-center gap-2 font-medium"><ProjectDot color={p.color} /><span className="truncate">{p.name}</span></span>
                        <span className="flex shrink-0 items-center gap-3 text-xs text-muted-foreground">
                          {p.overdue_count > 0 && <span className="font-medium text-destructive">{p.overdue_count} overdue</span>}
                          {p.due_date && <span>due {formatDay(p.due_date)}</span>}
                          <span className="w-9 text-right font-medium text-foreground tabular-nums">{p.progress}%</span>
                        </span>
                      </div>
                      <Progress value={p.progress} color={p.color} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Recent activity</CardTitle></CardHeader>
          <CardContent><ActivityFeed items={data.activity.slice(0, 8)} onOpenTask={onOpenTask} showProject /></CardContent>
        </Card>
      </div>

      {data.workload && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Team workload</CardTitle>
              <CardDescription>Open estimated hours against each person's weekly capacity</CardDescription>
            </div>
            <Button variant="ghost" size="sm" asChild><Link to="/app/team?tab=workload">Manage <ArrowRight /></Link></Button>
          </CardHeader>
          <CardContent className="px-0"><WorkloadTable rows={data.workload} /></CardContent>
        </Card>
      )}
    </div>
  )
}

function TrendChart({ data }: { data: Dashboard['completion_trend'] }) {
  const rows = data.map((d) => ({ ...d, label: formatDay(d.week) }))
  if (rows.every((r) => r.done === 0 && r.created === 0))
    return <p className="py-12 text-center text-sm text-muted-foreground">No tasks were created or completed in the last 8 weeks.</p>
  return (
    <div className="h-60" role="img" aria-label={`Tasks created and completed per week. ${rows.map((r) => `${r.label}: ${r.created} created, ${r.done} done`).join('; ')}.`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} barGap={2} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }} />
          <Tooltip
            cursor={{ fill: 'var(--accent)' }}
            contentStyle={{ background: 'var(--popover)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12, color: 'var(--popover-foreground)' }}
            labelFormatter={(l) => `Week of ${l}`}
          />
          <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: 'var(--muted-foreground)' }} />
          <Bar dataKey="created" name="Created" fill="var(--chart-2)" radius={[4, 4, 0, 0]} maxBarSize={18} />
          <Bar dataKey="done" name="Completed" fill="var(--chart-1)" radius={[4, 4, 0, 0]} maxBarSize={18} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** The account checklist from phase 1, shown only until it's finished. */
function GettingStarted() {
  const user = useAuthStore((s) => s.user)!
  const steps = [
    { done: user.is_email_verified, title: 'Confirm your email', to: null, hint: 'Use the link we emailed you.' },
    { done: !!user.job_title, title: 'Add your job title', to: '/app/settings/profile' },
  ]
  if (steps.every((s) => s.done)) return null
  return (
    <Card className="mb-4">
      <CardContent className="flex flex-col gap-2 sm:flex-row sm:items-center sm:gap-6">
        <p className="text-sm font-medium">Finish setting up your account</p>
        {steps.map((s) => (
          <span key={s.title} className="inline-flex items-center gap-2 text-sm">
            {s.done ? <Check className="size-4 text-success" /> : <CircleDashed className="size-4 text-muted-foreground" />}
            {!s.done && s.to ? (
              <Link to={s.to} className="text-primary hover:underline">{s.title}</Link>
            ) : (
              <span className={s.done ? 'text-muted-foreground line-through' : ''}>{s.title}</span>
            )}
            {!s.done && s.hint && <span className="text-xs text-muted-foreground">{s.hint}</span>}
          </span>
        ))}
      </CardContent>
    </Card>
  )
}
