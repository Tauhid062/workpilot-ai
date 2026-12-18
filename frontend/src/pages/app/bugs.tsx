import { Bug as BugIcon, ClipboardList, Paperclip, Plus, Search, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { EngineBadge } from '@/components/ai/ai-bits'
import { FormField } from '@/components/app/form-field'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { BUG_PRIORITY, BUG_STATUS, SEVERITY } from '@/features/finance/labels'
import { useProjects } from '@/features/projects/api'
import { type BugAssistResult, type QASummary, useBug, useBugAssist, useBugs, useBugStatus, useQASummary, useSaveBug } from '@/features/qa/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'
import { ApiError } from '@/services/api'
import type { BugInput, BugPriority, BugSeverity, BugStatus } from '@/types/finance'

export function BugsPage() {
  const { orgId, can } = useWorkspaceInfo()
  const [params, setParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('open')
  const [severity, setSeverity] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [summing, setSumming] = useState(false)
  const q = useDebounced(search, 300)
  const bugs = useBugs(orgId, {
    search: q || undefined,
    open: status === 'open' ? '1' : undefined,
    status: status && status !== 'open' ? status : undefined,
    severity: severity || undefined,
    page,
  })
  const selected = params.get('bug')
  const select = (id: string | null) => {
    const next = new URLSearchParams(params)
    if (id) next.set('bug', id)
    else next.delete('bug')
    setParams(next, { replace: true })
  }

  return (
    <div>
      <PageHeader
        title="Bugs"
        description="Bug reports across your projects. Developers move a bug through fixed and retesting; a lead closes it."
        actions={can('bugs.report') && (
          <>
            <Button variant="outline" onClick={() => setSumming(true)}><ClipboardList /> QA summary</Button>
            <Button onClick={() => setCreating(true)}><Plus /> Report a bug</Button>
          </>
        )}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground" />
          <Input aria-label="Search bugs" placeholder="Search bugs" className="pl-8" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} />
        </div>
        <NativeSelect aria-label="Status" className="w-40" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="open">Not closed</option>
          <option value="">All statuses</option>
          {Object.entries(BUG_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </NativeSelect>
        <NativeSelect aria-label="Severity" className="w-36" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(1) }}>
          <option value="">Any severity</option>
          {Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </NativeSelect>
      </div>

      <Card>
        <CardContent className="p-0">
          {bugs.isLoading ? (
            <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
          ) : bugs.isError ? (
            <ErrorState message={errorMessage(bugs.error)} onRetry={() => bugs.refetch()} />
          ) : bugs.data!.results.length === 0 ? (
            <EmptyState icon={BugIcon} title="No bugs here" description="Nothing matches these filters." className="py-12" />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Bug</TableHead>
                  <TableHead>Severity</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Assignee</TableHead>
                  <TableHead>Reported</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {bugs.data!.results.map((b) => (
                  <TableRow key={b.id} className="cursor-pointer" onClick={() => select(b.id)}>
                    <TableCell>
                      <button type="button" className="text-left" onClick={(e) => { e.stopPropagation(); select(b.id) }}>
                        <span className="mr-2 font-mono text-xs text-muted-foreground">{b.code}</span>
                        <span className="font-medium">{b.title}</span>
                      </button>
                      {b.attachment_count > 0 && <Paperclip className="ml-1 inline size-3 text-muted-foreground" aria-label={`${b.attachment_count} attachments`} />}
                    </TableCell>
                    <TableCell><Badge variant={SEVERITY[b.severity].tone}>{SEVERITY[b.severity].label}</Badge></TableCell>
                    <TableCell><Badge variant={BUG_STATUS[b.status].tone}>{BUG_STATUS[b.status].label}</Badge></TableCell>
                    <TableCell className="text-muted-foreground">{b.assignee?.full_name ?? 'Unassigned'}</TableCell>
                    <TableCell className="text-muted-foreground">{timeAgo(b.created_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {bugs.data && <Pagination page={page} count={bugs.data.count} onPage={setPage} />}

      {creating && <NewBugDialog orgId={orgId} onClose={() => setCreating(false)} onCreated={(id) => { setCreating(false); select(id) }} />}
      {selected && <BugDialog orgId={orgId} id={selected} onClose={() => select(null)} />}
      {summing && <QASummaryDialog orgId={orgId} onClose={() => setSumming(false)} />}
    </div>
  )
}

function NewBugDialog({ orgId, onClose, onCreated }: { orgId: string; onClose: () => void; onCreated: (id: string) => void }) {
  const projects = useProjects(orgId, { page_size: 100 })
  const save = useSaveBug(orgId)
  const assist = useBugAssist(orgId)
  const [help, setHelp] = useState<BugAssistResult>()
  const [form, setForm] = useState<BugInput>({ project: '', title: '', severity: 'medium', priority: 'medium' })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const set = (k: keyof BugInput) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value })

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    save.mutate({ body: form }, {
      onSuccess: (bug) => { toast.success(`${bug.code} reported`); onCreated(bug.id) },
      onError: (err) => {
        const fields = err instanceof ApiError ? err.fieldErrors() : {}
        setErrors(fields)
        if (!Object.keys(fields).length) toast.error(errorMessage(err))
      },
    })
  }

  const askAI = () => {
    if (!form.project || form.title.trim().length < 3) return toast.error('Choose a project and write a short title first.')
    assist.mutate(form, { onSuccess: setHelp, onError: (err) => toast.error(errorMessage(err)) })
  }
  const applyHelp = (h: BugAssistResult) => {
    const sev = h.suggestion.severity as BugSeverity
    setForm({
      ...form,
      title: h.suggestion.title || form.title,
      description: h.suggestion.description || form.description,
      steps_to_reproduce: h.suggestion.steps_to_reproduce.length ? h.suggestion.steps_to_reproduce.map((x, i) => `${i + 1}. ${x}`).join('\n') : form.steps_to_reproduce,
      expected_result: h.suggestion.expected_result || form.expected_result,
      actual_result: h.suggestion.actual_result || form.actual_result,
      severity: sev in SEVERITY ? sev : form.severity,
      test_cases: h.suggestion.test_cases,
    })
    setHelp(undefined)
    toast.success('Suggestion added to the form. Check it before you save.')
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] max-w-xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Report a bug</DialogTitle>
          <DialogDescription>Clear steps make a bug quicker to fix.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <FormField id="bug-project" label="Project" error={errors.project}>
            <NativeSelect id="bug-project" value={form.project} onChange={set('project')} required>
              <option value="">Choose a project</option>
              {projects.data?.results.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
          </FormField>
          <FormField id="bug-title" label="Title" error={errors.title}>
            <Input id="bug-title" value={form.title} onChange={set('title')} required minLength={3} />
          </FormField>
          <FormField id="bug-steps" label="Steps to reproduce" error={errors.steps_to_reproduce}>
            <Textarea id="bug-steps" rows={3} value={form.steps_to_reproduce ?? ''} onChange={set('steps_to_reproduce')} />
          </FormField>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="bug-expected" label="Expected result"><Textarea id="bug-expected" rows={2} value={form.expected_result ?? ''} onChange={set('expected_result')} /></FormField>
            <FormField id="bug-actual" label="Actual result"><Textarea id="bug-actual" rows={2} value={form.actual_result ?? ''} onChange={set('actual_result')} /></FormField>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <FormField id="bug-severity" label="Severity">
              <NativeSelect id="bug-severity" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value as BugSeverity })}>
                {Object.entries(SEVERITY).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="bug-priority" label="Priority">
              <NativeSelect id="bug-priority" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value as BugPriority })}>
                {Object.entries(BUG_PRIORITY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="bug-env" label="Environment"><Input id="bug-env" placeholder="Chrome 131, staging" value={form.environment ?? ''} onChange={set('environment')} /></FormField>
          </div>
          {help && <AssistPanel help={help} onUse={() => applyHelp(help)} />}
          <DialogFooter>
            <Button type="button" variant="ghost" className="sm:mr-auto" onClick={askAI} disabled={assist.isPending}>
              <Sparkles /> {assist.isPending ? 'Checking…' : 'Improve with AI'}
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Report bug'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function AssistPanel({ help, onUse }: { help: BugAssistResult; onUse: () => void }) {
  const sev = SEVERITY[help.suggestion.severity as BugSeverity]
  return (
    <div className="space-y-2 rounded-md border bg-muted/40 p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <p className="font-medium">Suggested report</p>
        <EngineBadge meta={help} />
      </div>
      {sev && <p><Badge variant={sev.tone}>{sev.label}</Badge> <span className="text-muted-foreground">{help.suggestion.severity_reason}</span></p>}
      {help.suggestion.missing_information.length > 0 && (
        <div>
          <p className="text-xs font-medium text-muted-foreground">Worth adding</p>
          <ul className="list-disc pl-5">{help.suggestion.missing_information.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
      {help.similar.length > 0 && (
        <div>
          <p className="text-xs font-medium text-muted-foreground">Bugs that look the same</p>
          <ul className="space-y-0.5">{help.similar.map((b) => <li key={b.id}>{b.code} · {b.title} <span className="text-muted-foreground">({BUG_STATUS[b.status]?.label ?? b.status})</span></li>)}</ul>
        </div>
      )}
      <Button type="button" size="sm" variant="outline" onClick={onUse}>Use this in the form</Button>
    </div>
  )
}

function QASummaryDialog({ orgId, onClose }: { orgId: string; onClose: () => void }) {
  const projects = useProjects(orgId, { page_size: 100 })
  const summary = useQASummary(orgId)
  const [project, setProject] = useState('')
  const [result, setResult] = useState<QASummary>()
  const run = () => {
    if (!project) return
    summary.mutate(project, { onSuccess: setResult, onError: (err) => toast.error(errorMessage(err)) })
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] max-w-lg overflow-y-auto">
        <DialogHeader>
          <DialogTitle>QA summary</DialogTitle>
          <DialogDescription>A short read on a project's bugs, written from the bugs stored for it.</DialogDescription>
        </DialogHeader>
        <div className="flex gap-2">
          <NativeSelect aria-label="Project" className="flex-1" value={project} onChange={(e) => { setProject(e.target.value); setResult(undefined) }}>
            <option value="">Choose a project</option>
            {projects.data?.results.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </NativeSelect>
          <Button onClick={run} disabled={!project || summary.isPending}><Sparkles /> {summary.isPending ? 'Writing…' : 'Write summary'}</Button>
        </div>
        {result && (
          <div className="space-y-3 text-sm">
            <div className="flex items-start justify-between gap-2">
              <p className="font-medium">{result.headline}</p>
              <EngineBadge meta={result} />
            </div>
            <p className="text-muted-foreground">{result.summary}</p>
            {result.risks.length > 0 && <div><p className="text-xs font-medium text-muted-foreground">Risks</p><ul className="list-disc pl-5">{result.risks.map((r) => <li key={r}>{r}</li>)}</ul></div>}
            {result.next_steps.length > 0 && <div><p className="text-xs font-medium text-muted-foreground">Next steps</p><ul className="list-disc pl-5">{result.next_steps.map((r) => <li key={r}>{r}</li>)}</ul></div>}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

function BugDialog({ orgId, id, onClose }: { orgId: string; id: string; onClose: () => void }) {
  const bug = useBug(orgId, id)
  const move = useBugStatus(orgId)
  const [resolution, setResolution] = useState('')
  const b = bug.data

  const change = (status: BugStatus) =>
    move.mutate({ id, status, resolution: resolution || undefined }, {
      onSuccess: () => toast.success(`Moved to ${BUG_STATUS[status].label.toLowerCase()}`),
      onError: (err) => toast.error(errorMessage(err)),
    })

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        {bug.isLoading ? (
          <><DialogTitle className="sr-only">Loading bug</DialogTitle><Skeleton className="h-40" /></>
        ) : bug.isError || !b ? (
          <><DialogTitle>Bug</DialogTitle><ErrorState message={errorMessage(bug.error)} onRetry={() => bug.refetch()} /></>
        ) : (
          <>
            <DialogHeader>
              <DialogTitle><span className="mr-2 font-mono text-sm text-muted-foreground">{b.code}</span>{b.title}</DialogTitle>
              <DialogDescription>
                {b.project.name} · reported by {b.reporter.full_name} {timeAgo(b.created_at)}
                {b.task_code && ` · linked to ${b.task_code}`}
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-wrap gap-2">
              <Badge variant={BUG_STATUS[b.status].tone}>{BUG_STATUS[b.status].label}</Badge>
              <Badge variant={SEVERITY[b.severity].tone}>{SEVERITY[b.severity].label} severity</Badge>
              <Badge variant="outline">{BUG_PRIORITY[b.priority]} priority</Badge>
              <Badge variant="outline">{b.assignee ? `Assigned to ${b.assignee.full_name}` : 'Unassigned'}</Badge>
            </div>
            <dl className="grid gap-3 text-sm">
              {([
                ['Description', b.description],
                ['Steps to reproduce', b.steps_to_reproduce],
                ['Expected', b.expected_result],
                ['Actual', b.actual_result],
                ['Environment', b.environment],
                ['Resolution', b.resolution],
              ] as const).filter(([, v]) => v).map(([k, v]) => (
                <div key={k}><dt className="text-xs font-medium text-muted-foreground">{k}</dt><dd className="mt-0.5 whitespace-pre-wrap">{v}</dd></div>
              ))}
              {b.duplicate_of_code && <div><dt className="text-xs font-medium text-muted-foreground">Duplicate of</dt><dd>{b.duplicate_of_code}</dd></div>}
            </dl>
            {b.attachments.length > 0 && (
              <div>
                <h3 className="mb-1 text-xs font-medium text-muted-foreground">Attachments</h3>
                <ul className="space-y-1 text-sm">
                  {b.attachments.map((a) => <li key={a.id}><a href={a.url} className="text-primary underline-offset-2 hover:underline">{a.original_name}</a> <span className="text-muted-foreground">({Math.ceil(a.size / 1024)} KB)</span></li>)}
                </ul>
              </div>
            )}
            {b.allowed_statuses.length > 0 && (
              <div className="grid gap-2 rounded-lg border p-3">
                <FormField id="bug-resolution" label="Note (optional)" hint="Saved as the resolution when you mark it fixed or closed.">
                  <Textarea id="bug-resolution" rows={2} value={resolution} onChange={(e) => setResolution(e.target.value)} />
                </FormField>
                <div className="flex flex-wrap gap-2">
                  {b.allowed_statuses.map((s) => (
                    <Button key={s} size="sm" variant={s === 'closed' || s === 'fixed' ? 'default' : 'outline'} disabled={move.isPending} onClick={() => change(s)}>
                      Move to {BUG_STATUS[s].label.toLowerCase()}
                    </Button>
                  ))}
                </div>
              </div>
            )}
            {b.activity.length > 0 && (
              <div>
                <h3 className="mb-1 text-xs font-medium text-muted-foreground">History</h3>
                <ul className="space-y-1 text-[13px] text-muted-foreground">
                  {b.activity.slice(0, 10).map((a) => <li key={a.id}>{a.actor?.full_name ?? 'Someone'} {a.verb.replace(/_/g, ' ')} · {timeAgo(a.created_at)}</li>)}
                </ul>
              </div>
            )}
          </>
        )}
      </DialogContent>
    </Dialog>
  )
}
