import { CalendarRange, FolderPlus, Sparkles, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { DemoModeNotice, EngineBadge, Estimate, EstimateNote } from '@/components/ai/ai-bits'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { ErrorState } from '@/components/app/states'
import { PriorityIcon } from '@/components/work/bits'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { useApplyPlan, useDiscardPlan, useGeneratePlan, usePlan, usePlans, useRequirements } from '@/features/ai/api'
import { useClients } from '@/features/clients/api'
import { useProjects, useWorkload } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import type { PlanInputs, ProjectPlan, ProjectPlanBody } from '@/types/ai'

const NONE = '__none__'

export function PlannerPage() {
  const { planId } = useParams()
  return planId ? <PlanDetail id={planId} /> : <PlannerHome />
}

function PlannerHome() {
  const { orgId } = useWorkspaceInfo()
  const plans = usePlans(orgId)
  return (
    <div>
      <PageHeader title="AI project planner" description="Describe the work and your constraints. You get a draft roadmap, tasks and risks to review before anything is saved." />
      <DemoModeNotice orgId={orgId} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <PlanForm />
        <Card className="h-fit">
          <CardHeader><CardTitle>Earlier plans</CardTitle></CardHeader>
          <CardContent className="pt-0">
            {plans.isLoading ? (
              <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
            ) : plans.isError ? (
              <ErrorState message={errorMessage(plans.error)} onRetry={() => plans.refetch()} className="py-6" />
            ) : plans.data!.results.length === 0 ? (
              <p className="py-4 text-sm text-muted-foreground">No plans yet.</p>
            ) : (
              <ul className="-mx-2 space-y-0.5">
                {plans.data!.results.map((p) => (
                  <li key={p.id}>
                    <Link to={p.id} className="block rounded-md px-2 py-2 hover:bg-muted">
                      <span className="block truncate text-sm font-medium">{p.title}</span>
                      <span className="mt-0.5 block text-xs capitalize text-muted-foreground">
                        {p.status}{p.applied_project && ` · ${p.applied_project.key}`}{p.is_demo && ' · Demo'}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function PlanForm() {
  const { orgId, workspace } = useWorkspaceInfo()
  const navigate = useNavigate()
  const generate = useGeneratePlan(orgId)
  const projects = useProjects(orgId, { page_size: 100, ordering: 'name' })
  const requirements = useRequirements(orgId)
  const [f, setF] = useState({
    title: '', description: '', requirements: '', team_size: '', skills: '', budget: '',
    currency: workspace.organization.currency || 'USD', start_date: '', deadline: '', project: NONE, requirement: NONE,
  })
  const [error, setError] = useState<string>()
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value })

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!f.description.trim() && !f.requirements.trim() && f.requirement === NONE && f.project === NONE)
      return setError('Describe the project, paste requirements, or pick an analysis or project to start from.')
    if (f.start_date && f.deadline && f.deadline < f.start_date) return setError("The deadline can't be before the start date.")
    setError(undefined)
    const body: PlanInputs = {
      title: f.title.trim(),
      description: f.description,
      requirements: f.requirements,
      team_size: f.team_size ? Number(f.team_size) : null,
      skills: f.skills.split(',').map((s) => s.trim()).filter(Boolean),
      budget: f.budget ? f.budget : null,
      currency: f.currency.trim().toUpperCase().slice(0, 3),
      start_date: f.start_date || null,
      deadline: f.deadline || null,
      project_id: f.project === NONE ? null : f.project,
      requirement_id: f.requirement === NONE ? null : f.requirement,
    }
    try {
      const plan = await generate.mutateAsync(body)
      navigate(plan.id)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>New plan</CardTitle>
        <CardDescription>Budgets and dates you give are treated as constraints. The plan's own figures are estimates.</CardDescription>
      </CardHeader>
      <CardContent className="pt-0">
        <form onSubmit={submit} className="grid gap-4">
          <FormField id="pl-title" label="Title" hint="Optional">
            <Input id="pl-title" value={f.title} maxLength={200} onChange={set('title')} placeholder="Clinic booking app" />
          </FormField>
          <FormField id="pl-desc" label="Project description">
            <Textarea id="pl-desc" rows={4} value={f.description} maxLength={20000} onChange={set('description')} />
          </FormField>
          <FormField id="pl-req" label="Requirements" hint="Optional. Paste a list, or start from an analysis below.">
            <Textarea id="pl-req" rows={4} value={f.requirements} maxLength={20000} onChange={set('requirements')} />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="pl-from-req" label="Start from an analysis">
              <Select value={f.requirement} onValueChange={(v) => setF({ ...f, requirement: v })}>
                <SelectTrigger id="pl-from-req"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>None</SelectItem>
                  {requirements.data?.results.map((r) => <SelectItem key={r.id} value={r.id}>{r.title}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
            <FormField id="pl-project" label="Plan for an existing project">
              <Select value={f.project} onValueChange={(v) => setF({ ...f, project: v })}>
                <SelectTrigger id="pl-project"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>A new project</SelectItem>
                  {projects.data?.results.map((p) => <SelectItem key={p.id} value={p.id}>{p.key} · {p.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
            <FormField id="pl-team" label="Team size">
              <Input id="pl-team" type="number" min={1} max={200} value={f.team_size} onChange={set('team_size')} />
            </FormField>
            <FormField id="pl-skills" label="Skills on the team" hint="Comma-separated. Your teammates' listed skills are added.">
              <Input id="pl-skills" value={f.skills} onChange={set('skills')} placeholder="React, Django, design" />
            </FormField>
            <div className="grid grid-cols-[1fr_88px] gap-2">
              <FormField id="pl-budget" label="Budget">
                <Input id="pl-budget" type="number" min={0} step="0.01" value={f.budget} onChange={set('budget')} />
              </FormField>
              <FormField id="pl-cur" label="Currency">
                <Input id="pl-cur" value={f.currency} maxLength={3} onChange={set('currency')} />
              </FormField>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <FormField id="pl-start" label="Start"><Input id="pl-start" type="date" value={f.start_date} onChange={set('start_date')} /></FormField>
              <FormField id="pl-deadline" label="Deadline"><Input id="pl-deadline" type="date" value={f.deadline} onChange={set('deadline')} /></FormField>
            </div>
          </div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex items-center justify-end gap-3">
            {generate.isPending && <span className="text-sm text-muted-foreground" role="status">Planning. This can take up to a minute.</span>}
            <Button type="submit" loading={generate.isPending}><Sparkles /> Generate plan</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

function PlanDetail({ id }: { id: string }) {
  const { orgId } = useWorkspaceInfo()
  const navigate = useNavigate()
  const q = usePlan(orgId, id)
  const discard = useDiscardPlan(orgId)
  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-48" /><Skeleton className="h-72" /></div>
  if (q.isError) return <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  const plan = q.data!
  const body = plan.plan
  const draft = plan.status === 'draft'
  return (
    <div>
      <div className="mb-2 text-sm"><Link to=".." relative="path" className="text-muted-foreground hover:text-foreground">AI project planner</Link></div>
      <PageHeader
        title={plan.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Badge variant={plan.status === 'applied' ? 'success' : plan.status === 'discarded' ? 'outline' : 'neutral'} className="capitalize">{plan.status}</Badge>
            <EngineBadge meta={plan} />
            {plan.applied_project && <Link to={`/app/projects/${plan.applied_project.id}`} className="text-primary hover:underline">Open {plan.applied_project.key}</Link>}
          </span>
        }
        actions={draft && (
          <>
            <ConfirmDialog
              trigger={<Button variant="ghost"><Trash2 /> Discard</Button>}
              title="Discard this plan?"
              description="It stays in your history marked as discarded. Nothing in your projects changes."
              confirmLabel="Discard"
              onConfirm={() => discard.mutateAsync(plan.id).then(() => { toast.success('Plan discarded'); navigate('..', { relative: 'path' }) }, (e) => { toast.error(errorMessage(e)); throw e })}
            />
            <ApplyDialog plan={plan} />
          </>
        )}
      />
      {plan.is_demo && <DemoModeNotice orgId={orgId} />}
      <div className="space-y-4">
        <Card>
          <CardHeader><CardTitle>Summary</CardTitle></CardHeader>
          <CardContent className="space-y-3 pt-0 text-sm">
            <p className="leading-relaxed">{body.summary}</p>
            <EstimateNote>{body.timeline_note}</EstimateNote>
            <EstimateNote>{body.budget_note}</EstimateNote>
            {body.assumptions.length > 0 && (
              <div>
                <p className="mb-1 text-xs font-medium text-muted-foreground">Assumptions</p>
                <ul className="list-disc space-y-0.5 pl-5">{body.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul>
              </div>
            )}
          </CardContent>
        </Card>
        <Roadmap body={body} />
        <TasksCard plan={plan} />
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Roles needed</CardTitle></CardHeader>
            <CardContent className="pt-0">
              <ul className="divide-y text-sm">
                {body.roles.map((r, i) => (
                  <li key={i} className="py-2"><span className="font-medium">{r.count} × {r.role}</span><span className="block text-muted-foreground">{r.why}</span></li>
                ))}
              </ul>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Risks</CardTitle></CardHeader>
            <CardContent className="pt-0">
              <ul className="divide-y text-sm">
                {body.risks.map((r, i) => (
                  <li key={i} className="py-2">
                    <span className="flex flex-wrap items-center gap-2 font-medium">
                      {r.risk}
                      <Badge variant="neutral" className="font-normal">Likelihood: {r.likelihood}</Badge>
                      <Badge variant={r.impact === 'high' ? 'danger' : 'neutral'} className="font-normal">Impact: {r.impact}</Badge>
                    </span>
                    <span className="block text-muted-foreground">{r.mitigation}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}

/** Phases as bars on a week scale. */
function Roadmap({ body }: { body: ProjectPlanBody }) {
  const total = Math.max(1, ...body.roadmap.map((r) => r.end_week))
  return (
    <Card>
      <CardHeader>
        <CardTitle>Roadmap</CardTitle>
        <CardDescription><Estimate>About {total} weeks in all</Estimate></CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 pt-0">
        {body.roadmap.map((r, i) => {
          const left = ((r.start_week - 1) / total) * 100
          const width = Math.max(((r.end_week - r.start_week + 1) / total) * 100, 3)
          const milestones = body.milestones.filter((m) => m.phase.toLowerCase() === r.phase.toLowerCase())
          return (
            <div key={i} className="grid gap-1 sm:grid-cols-[180px_1fr] sm:items-center sm:gap-4">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{r.phase}</p>
                <p className="truncate text-xs text-muted-foreground">{r.goal}</p>
              </div>
              <div>
                <div className="relative h-6 rounded bg-muted">
                  <div
                    className="absolute inset-y-0 flex items-center rounded bg-primary px-2 text-[11px] font-medium text-primary-foreground"
                    style={{ left: `${left}%`, width: `${width}%` }}
                    title={`Weeks ${r.start_week} to ${r.end_week} (estimate)`}
                  >
                    <span className="truncate">W{r.start_week}–{r.end_week}</span>
                  </div>
                </div>
                {milestones.length > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">Milestone: {milestones.map((m) => `${m.title} (week ${m.week_estimate}, est.)`).join(' · ')}</p>
                )}
              </div>
            </div>
          )
        })}
      </CardContent>
    </Card>
  )
}

function TasksCard({ plan }: { plan: ProjectPlan }) {
  const tasks = plan.plan.tasks
  const days = tasks.reduce((n, t) => n + t.estimate_days, 0)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Tasks</CardTitle>
        <CardDescription>{tasks.length} tasks · <Estimate>{Math.round(days * 10) / 10} working days</Estimate></CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto pt-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-14">Key</TableHead>
              <TableHead>Task</TableHead>
              <TableHead>Role and skills</TableHead>
              <TableHead className="text-right">Estimate</TableHead>
              <TableHead>Depends on</TableHead>
              {plan.status === 'draft' && <TableHead>Suggested</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {tasks.map((t) => {
              const s = plan.assignee_suggestions[t.key]
              return (
                <TableRow key={t.key}>
                  <TableCell className="font-mono text-xs">{t.key}</TableCell>
                  <TableCell>
                    <span className="flex items-center gap-2"><PriorityIcon priority={t.priority} /><span className="font-medium">{t.title}</span></span>
                    <span className="block text-xs text-muted-foreground">{t.phase}</span>
                  </TableCell>
                  <TableCell className="text-xs">
                    {t.role}
                    <span className="mt-0.5 flex flex-wrap gap-1">{t.skills.map((sk) => <Badge key={sk} variant="neutral">{sk}</Badge>)}</span>
                  </TableCell>
                  <TableCell className="text-right text-xs tabular-nums"><Estimate>{t.estimate_days} d</Estimate></TableCell>
                  <TableCell className="font-mono text-xs">{t.depends_on.join(', ') || '—'}</TableCell>
                  {plan.status === 'draft' && (
                    <TableCell className="text-xs">{s ? <span title={s.reason}>{s.name}</span> : <span className="text-muted-foreground">No match</span>}</TableCell>
                  )}
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}

function ApplyDialog({ plan }: { plan: ProjectPlan }) {
  const { orgId, can } = useWorkspaceInfo()
  const navigate = useNavigate()
  const apply = useApplyPlan(orgId)
  const people = useWorkload(orgId, can('members.view'))
  const clients = useClients(orgId, { page_size: 100 }, can('clients.view'))
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(plan.title)
  const [key, setKey] = useState('')
  const [client, setClient] = useState(NONE)
  const [start, setStart] = useState(plan.inputs.start_date ?? '')
  const initial = useMemo(
    () => Object.fromEntries(plan.plan.tasks.map((t) => [t.key, plan.assignee_suggestions[t.key]?.user_id ?? NONE])),
    [plan],
  )
  const [assign, setAssign] = useState<Record<string, string>>(initial)
  const existing = plan.project

  const submit = async () => {
    try {
      const res = await apply.mutateAsync({
        id: plan.id,
        body: {
          confirm: true,
          project_id: existing?.id ?? null,
          name: existing ? '' : name.trim(),
          key: existing ? '' : key.trim(),
          client_id: client === NONE ? null : client,
          start_date: start || null,
          assignments: Object.fromEntries(Object.entries(assign).map(([k, v]) => [k, v === NONE ? null : v])),
        },
      })
      toast.success(existing ? `Added the plan to ${res.key}` : `Created ${res.key}`)
      setOpen(false)
      navigate(`/app/projects/${res.project_id}`)
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}><FolderPlus /> {existing ? `Add to ${existing.key}` : 'Create project'}</Button>
      <Dialog open={open} onOpenChange={(o) => !apply.isPending && setOpen(o)}>
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>{existing ? `Add this plan to ${existing.name}?` : 'Create a project from this plan?'}</DialogTitle>
            <DialogDescription>
              Nothing is saved until you confirm. {plan.plan.milestones.length} milestones and {plan.plan.tasks.length} tasks are added to the backlog.
              Suggested people are only preselected; change or clear any of them.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            {!existing && (
              <div className="grid grid-cols-[1fr_120px] gap-3">
                <FormField id="ap-name" label="Project name"><Input id="ap-name" value={name} maxLength={160} onChange={(e) => setName(e.target.value)} /></FormField>
                <FormField id="ap-key" label="Key" hint="Optional"><Input id="ap-key" value={key} maxLength={6} onChange={(e) => setKey(e.target.value.toUpperCase())} placeholder="AUTO" /></FormField>
              </div>
            )}
            <div className="grid gap-3 sm:grid-cols-2">
              {!existing && can('clients.view') && (
                <FormField id="ap-client" label="Client">
                  <Select value={client} onValueChange={setClient}>
                    <SelectTrigger id="ap-client"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value={NONE}>Internal project</SelectItem>
                      {clients.data?.results.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </FormField>
              )}
              <FormField id="ap-start" label="Start date" hint="Milestone dates count from here">
                <Input id="ap-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
              </FormField>
            </div>
            {can('members.view') && (
              <div>
                <p className="mb-2 text-sm font-medium">Assignees</p>
                <div className="max-h-72 space-y-1.5 overflow-y-auto rounded-md border p-2">
                  {plan.plan.tasks.map((t) => (
                    <div key={t.key} className="grid grid-cols-[1fr_200px] items-center gap-2">
                      <span className="truncate text-sm"><span className="font-mono text-xs text-muted-foreground">{t.key}</span> {t.title}</span>
                      <Select value={assign[t.key] ?? NONE} onValueChange={(v) => setAssign({ ...assign, [t.key]: v })}>
                        <SelectTrigger aria-label={`Assignee for ${t.title}`} className="h-8"><SelectValue /></SelectTrigger>
                        <SelectContent>
                          <SelectItem value={NONE}>Unassigned</SelectItem>
                          {people.data?.map((p) => <SelectItem key={p.user.id} value={p.user.id}>{p.user.full_name}</SelectItem>)}
                        </SelectContent>
                      </Select>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)} disabled={apply.isPending}>Cancel</Button>
            <Button loading={apply.isPending} disabled={!existing && !name.trim()} onClick={submit}>
              <CalendarRange /> {existing ? 'Add to project' : 'Create project'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
