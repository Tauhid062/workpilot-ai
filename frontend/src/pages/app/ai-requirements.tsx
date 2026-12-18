import { Check, ClipboardList, FolderPlus, Pencil, Plus, RotateCw, Send, Trash2, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { DemoModeNotice, EngineBadge, Estimate } from '@/components/ai/ai-bits'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import {
  useAnalyzeRequirements,
  useConvertRequirement,
  useDecideItem,
  useDeleteRequirement,
  useEditSection,
  useRegenerateSection,
  useRequirement,
  useRequirements,
  useShareRequirement,
} from '@/features/ai/api'
import { blankItem, itemId, keptCount, SECTION_FIELDS, STRING_SECTIONS, type FieldDef } from '@/features/ai/fields'
import { ITEM_SECTIONS, SECTION_LABELS } from '@/features/ai/labels'
import { useClients } from '@/features/clients/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { Decision, ItemSectionKey, Requirement, RequirementStatus, SectionKey } from '@/types/ai'

const NONE = '__none__'
const MIN = 20
const MAX = 20000

const STATUS: Record<RequirementStatus, { label: string; variant: 'neutral' | 'info' | 'success' | 'outline' }> = {
  draft: { label: 'Draft', variant: 'neutral' },
  shared: { label: 'Shared with the team', variant: 'info' },
  converted: { label: 'Turned into a project', variant: 'success' },
  archived: { label: 'Archived', variant: 'outline' },
}

export function RequirementsPage() {
  const { requirementId } = useParams()
  return requirementId ? <RequirementDetail id={requirementId} /> : <RequirementsHome />
}

// --- list + analyze form -------------------------------------------------------
function RequirementsHome() {
  const { orgId, isClient, can } = useWorkspaceInfo()
  const list = useRequirements(orgId)
  return (
    <div>
      <PageHeader
        title="Requirement analyzer"
        description={isClient
          ? 'Describe what you need. You get a structured brief you can review and share with the team.'
          : 'Paste a client brief or your own notes. You get a structured analysis to review before anything is created.'}
      />
      <DemoModeNotice orgId={orgId} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <AnalyzeForm canPickClient={!isClient && can('clients.view')} />
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>Earlier analyses</CardTitle>
          </CardHeader>
          <CardContent className="pt-0">
            {list.isLoading ? (
              <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
            ) : list.isError ? (
              <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} className="py-6" />
            ) : list.data!.results.length === 0 ? (
              <p className="py-4 text-sm text-muted-foreground">Nothing yet. Your analyses show up here.</p>
            ) : (
              <ul className="-mx-2 space-y-0.5">
                {list.data!.results.map((r) => (
                  <li key={r.id}>
                    <Link to={r.id} className="block rounded-md px-2 py-2 hover:bg-muted">
                      <span className="block truncate text-sm font-medium">{r.title}</span>
                      <span className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground">
                        {STATUS[r.status].label}
                        {r.client && <>· {r.client.name}</>}
                        {r.is_demo && <>· Demo</>}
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

function AnalyzeForm({ canPickClient }: { canPickClient: boolean }) {
  const { orgId } = useWorkspaceInfo()
  const navigate = useNavigate()
  const analyze = useAnalyzeRequirements(orgId)
  const clients = useClients(orgId, { page_size: 100 }, canPickClient)
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [client, setClient] = useState(NONE)
  const [error, setError] = useState<string>()
  const length = text.trim().length

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (length < MIN) return setError(`Write at least ${MIN} characters so there is something to analyze.`)
    setError(undefined)
    try {
      const req = await analyze.mutateAsync({ title: title.trim(), text, client_id: client === NONE ? null : client })
      navigate(req.id)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>New analysis</CardTitle>
        <CardDescription>The analysis is a draft. You review each part before it becomes a project.</CardDescription>
      </CardHeader>
      <CardContent className="pt-0">
        <form onSubmit={submit} className="grid gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="req-title" label="Title" hint="Optional. We'll suggest one.">
              <Input id="req-title" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="Booking app for a dental clinic" />
            </FormField>
            {canPickClient && (
              <FormField id="req-client" label="Client">
                <Select value={client} onValueChange={setClient}>
                  <SelectTrigger id="req-client"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value={NONE}>No client</SelectItem>
                    {clients.data?.results.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </FormField>
            )}
          </div>
          <FormField id="req-text" label="Requirements" error={error} hint={`${length.toLocaleString()} of ${MAX.toLocaleString()} characters`}>
            <Textarea
              id="req-text"
              value={text}
              maxLength={MAX}
              rows={12}
              onChange={(e) => setText(e.target.value)}
              placeholder="We need a web app where patients book appointments, get SMS reminders and pay online. Staff should see a daily calendar…"
              aria-invalid={!!error}
            />
          </FormField>
          <div className="flex items-center justify-end gap-3">
            {analyze.isPending && <span className="text-sm text-muted-foreground" role="status">Analyzing. This can take up to a minute.</span>}
            <Button type="submit" loading={analyze.isPending}><ClipboardList /> Analyze</Button>
          </div>
        </form>
      </CardContent>
    </Card>
  )
}

// --- detail ---------------------------------------------------------------------
function RequirementDetail({ id }: { id: string }) {
  const { orgId, isClient, can } = useWorkspaceInfo()
  const navigate = useNavigate()
  const q = useRequirement(orgId, id)
  const share = useShareRequirement(orgId)
  const remove = useDeleteRequirement(orgId)

  if (q.isLoading)
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-80" />
        {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40" />)}
      </div>
    )
  if (q.isError) return <ErrorState message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  const req = q.data!
  const locked = req.status === 'converted'
  const canConvert = !isClient && can('projects.create') && !locked

  return (
    <div>
      <div className="mb-2 text-sm">
        <Link to=".." relative="path" className="text-muted-foreground hover:text-foreground">Requirement analyzer</Link>
      </div>
      <PageHeader
        title={req.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <Badge variant={STATUS[req.status].variant}>{STATUS[req.status].label}</Badge>
            <EngineBadge meta={req} />
            {req.client && <span>for {req.client.name}</span>}
            {req.converted_project && (
              <Link to={`/app/projects/${req.converted_project.id}`} className="text-primary hover:underline">
                Open {req.converted_project.key}
              </Link>
            )}
          </span>
        }
        actions={
          <>
            {isClient && req.status === 'draft' && (
              <ConfirmDialog
                destructive={false}
                trigger={<Button variant="outline"><Send /> Share with the team</Button>}
                title="Share this brief with the team?"
                description="The team sees the analysis and gets it as a new project request. You can keep editing until they start work."
                confirmLabel="Share"
                onConfirm={() =>
                  share.mutateAsync({ id: req.id, body: {} }).then(
                    () => toast.success('Shared with the team'),
                    (e) => {
                      toast.error(errorMessage(e))
                      throw e
                    },
                  )
                }
              />
            )}
            {canConvert && <ConvertDialog req={req} />}
            {!locked && (
              <ConfirmDialog
                trigger={<Button variant="ghost" size="icon" aria-label="Delete analysis"><Trash2 /></Button>}
                title="Delete this analysis?"
                description="The analysis and your decisions are removed. Projects made from it stay."
                confirmLabel="Delete"
                onConfirm={() =>
                  remove.mutateAsync(req.id).then(
                    () => {
                      toast.success('Analysis deleted')
                      navigate('..', { relative: 'path' })
                    },
                    (e) => {
                      toast.error(errorMessage(e))
                      throw e
                    },
                  )
                }
              />
            )}
          </>
        }
      />
      {req.is_demo && <DemoModeNotice orgId={orgId} />}
      <div className="space-y-4">
        <OverviewCard req={req} locked={locked} />
        {ITEM_SECTIONS.map((s) => <SectionCard key={s} req={req} section={s} locked={locked} />)}
        <details className="rounded-lg border px-4 py-3 text-sm">
          <summary className="cursor-pointer font-medium">Original text</summary>
          <p className="mt-3 whitespace-pre-wrap text-muted-foreground">{req.input_text}</p>
        </details>
      </div>
    </div>
  )
}

function SectionActions({ req, section, onEdit, locked }: { req: Requirement; section: SectionKey; onEdit: () => void; locked: boolean }) {
  const { orgId } = useWorkspaceInfo()
  const regen = useRegenerateSection(orgId)
  const [open, setOpen] = useState(false)
  const [instructions, setInstructions] = useState('')
  if (locked) return null
  return (
    <div className="flex items-center gap-1">
      <Button variant="ghost" size="sm" onClick={onEdit}><Pencil /> Edit</Button>
      <Button variant="ghost" size="sm" onClick={() => setOpen(true)}><RotateCw /> Regenerate</Button>
      <Dialog open={open} onOpenChange={(o) => !regen.isPending && setOpen(o)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Regenerate {SECTION_LABELS[section].toLowerCase()}</DialogTitle>
            <DialogDescription>This section is written again from the original text. Your edits and decisions in it are replaced.</DialogDescription>
          </DialogHeader>
          <FormField id="regen-instructions" label="What should change?" hint="Optional">
            <Textarea id="regen-instructions" rows={3} maxLength={2000} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Focus on mobile, and keep it to five items" />
          </FormField>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)} disabled={regen.isPending}>Cancel</Button>
            <Button
              loading={regen.isPending}
              onClick={async () => {
                try {
                  await regen.mutateAsync({ id: req.id, body: { section, instructions } })
                  toast.success(`${SECTION_LABELS[section]} regenerated`)
                  setOpen(false)
                  setInstructions('')
                } catch (e) {
                  toast.error(errorMessage(e))
                }
              }}
            >
              Regenerate
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function OverviewCard({ req, locked }: { req: Requirement; locked: boolean }) {
  const { orgId } = useWorkspaceInfo()
  const edit = useEditSection(orgId)
  const o = req.analysis.overview
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState({ summary: o.summary, project_type: o.project_type, users: o.target_users.join('\n') })
  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle>{SECTION_LABELS.overview}</CardTitle>
          <CardDescription>{o.project_type}</CardDescription>
        </div>
        <SectionActions req={req} section="overview" locked={locked} onEdit={() => {
          setDraft({ summary: o.summary, project_type: o.project_type, users: o.target_users.join('\n') })
          setEditing(true)
        }} />
      </CardHeader>
      <CardContent className="pt-0">
        {editing ? (
          <div className="grid gap-3">
            <FormField id="ov-type" label="Project type"><Input id="ov-type" value={draft.project_type} onChange={(e) => setDraft({ ...draft, project_type: e.target.value })} /></FormField>
            <FormField id="ov-summary" label="Summary"><Textarea id="ov-summary" rows={4} value={draft.summary} onChange={(e) => setDraft({ ...draft, summary: e.target.value })} /></FormField>
            <FormField id="ov-users" label="Target users" hint="One per line"><Textarea id="ov-users" rows={3} value={draft.users} onChange={(e) => setDraft({ ...draft, users: e.target.value })} /></FormField>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setEditing(false)}>Cancel</Button>
              <Button
                loading={edit.isPending}
                onClick={async () => {
                  try {
                    await edit.mutateAsync({ id: req.id, body: { section: 'overview', value: { summary: draft.summary, project_type: draft.project_type, target_users: lines(draft.users) } } })
                    setEditing(false)
                    toast.success('Overview saved')
                  } catch (e) {
                    toast.error(errorMessage(e))
                  }
                }}
              >
                Save
              </Button>
            </div>
          </div>
        ) : (
          <>
            <p className="text-sm leading-relaxed">{o.summary}</p>
            {o.target_users.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-muted-foreground">Target users:</span>
                {o.target_users.map((u) => <Badge key={u} variant="neutral">{u}</Badge>)}
              </div>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}

const lines = (s: string) => s.split('\n').map((l) => l.trim()).filter(Boolean)

function SectionCard({ req, section, locked }: { req: Requirement; section: ItemSectionKey; locked: boolean }) {
  const items = (req.analysis[section] ?? []) as unknown[]
  const decisions = req.decisions[section]
  const [editing, setEditing] = useState(false)
  const accepted = Object.values(decisions ?? {}).filter((d) => d === 'accepted').length
  const rejected = Object.values(decisions ?? {}).filter((d) => d === 'rejected').length
  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
        <div>
          <CardTitle>{SECTION_LABELS[section]}</CardTitle>
          <CardDescription>
            {items.length} {items.length === 1 ? 'item' : 'items'}
            {accepted > 0 && ` · ${accepted} accepted`}
            {rejected > 0 && ` · ${rejected} rejected`}
          </CardDescription>
        </div>
        <SectionActions req={req} section={section} locked={locked} onEdit={() => setEditing(true)} />
      </CardHeader>
      <CardContent className="pt-0">
        {editing ? (
          <SectionEditor req={req} section={section} onDone={() => setEditing(false)} />
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing here.</p>
        ) : (
          <ul className="divide-y">
            {items.map((item, i) => (
              <ItemRow key={itemId(item, i)} req={req} section={section} item={item} index={i} decision={decisions?.[itemId(item, i)]} locked={locked} />
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

function ItemRow({ req, section, item, index, decision, locked }: {
  req: Requirement
  section: ItemSectionKey
  item: unknown
  index: number
  decision?: Decision
  locked: boolean
}) {
  const { orgId } = useWorkspaceInfo()
  const decide = useDecideItem(orgId)
  const id = itemId(item, index)
  const set = (d: Decision) =>
    decide.mutate(
      { id: req.id, body: { section, item_id: id, decision: decision === d ? 'clear' : d } },
      { onError: (e) => toast.error(errorMessage(e)) },
    )
  return (
    <li className={cn('flex items-start gap-3 py-2.5', decision === 'rejected' && 'opacity-55')}>
      <div className="min-w-0 flex-1">
        <ItemBody section={section} item={item} rejected={decision === 'rejected'} />
      </div>
      {!locked && (
        <div className="flex shrink-0 gap-1" role="group" aria-label="Keep or drop this item">
          <Button
            variant={decision === 'accepted' ? 'default' : 'ghost'}
            size="icon-sm"
            aria-pressed={decision === 'accepted'}
            aria-label="Accept"
            disabled={decide.isPending}
            onClick={() => set('accepted')}
          >
            <Check />
          </Button>
          <Button
            variant={decision === 'rejected' ? 'destructive' : 'ghost'}
            size="icon-sm"
            aria-pressed={decision === 'rejected'}
            aria-label="Reject"
            disabled={decide.isPending}
            onClick={() => set('rejected')}
          >
            <X />
          </Button>
        </div>
      )}
    </li>
  )
}

function ItemBody({ section, item, rejected }: { section: ItemSectionKey; item: unknown; rejected: boolean }) {
  if (typeof item === 'string') return <p className={cn('text-sm', rejected && 'line-through')}>{item}</p>
  const fields = SECTION_FIELDS[section as keyof typeof SECTION_FIELDS]
  const rec = item as Record<string, unknown>
  const [head, ...rest] = fields
  return (
    <div className="text-sm">
      <p className={cn('flex flex-wrap items-center gap-2 font-medium', rejected && 'line-through')}>
        {String(rec[head.key] ?? '')}
        {rest.filter((f) => f.kind === 'enum').map((f) => <Badge key={f.key} variant="neutral" className="font-normal">{f.label}: {String(rec[f.key])}</Badge>)}
        {rest.filter((f) => f.kind === 'number').map((f) => (
          <span key={f.key} className="text-xs font-normal text-muted-foreground"><Estimate>{String(rec[f.key])} {f.unit}</Estimate></span>
        ))}
      </p>
      {rest.filter((f) => f.kind === 'text').length > 0 && (
        <p className="mt-0.5 text-xs text-muted-foreground">
          {rest.filter((f) => f.kind === 'text').map((f) => `${f.label}: ${rec[f.key]}`).join(' · ')}
        </p>
      )}
      {rest.filter((f) => f.kind === 'long').map((f) => (
        <p key={f.key} className="mt-0.5 text-muted-foreground">
          {fields.filter((x) => x.kind === 'long').length > 1 && <span className="font-medium text-foreground/80">{f.label}: </span>}
          {String(rec[f.key] ?? '')}
        </p>
      ))}
    </div>
  )
}

function SectionEditor({ req, section, onDone }: { req: Requirement; section: ItemSectionKey; onDone: () => void }) {
  const { orgId } = useWorkspaceInfo()
  const edit = useEditSection(orgId)
  const isStrings = STRING_SECTIONS.includes(section)
  const fields = isStrings ? [] : SECTION_FIELDS[section as keyof typeof SECTION_FIELDS]
  const [items, setItems] = useState<unknown[]>(() => structuredClone(req.analysis[section] as unknown[]))
  const [text, setText] = useState(() => (isStrings ? (req.analysis[section] as string[]).join('\n') : ''))

  const save = async () => {
    const value = isStrings
      ? lines(text)
      : (items as Record<string, unknown>[]).map((it) => {
          const out: Record<string, unknown> = { ...it }
          for (const f of fields) if (f.kind === 'number') out[f.key] = Number(out[f.key]) || 0
          return out
        })
    try {
      await edit.mutateAsync({ id: req.id, body: { section, value } })
      toast.success(`${SECTION_LABELS[section]} saved`)
      onDone()
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <div className="grid gap-3">
      {isStrings ? (
        <FormField id={`edit-${section}`} label={SECTION_LABELS[section]} hint="One per line">
          <Textarea id={`edit-${section}`} rows={6} value={text} onChange={(e) => setText(e.target.value)} />
        </FormField>
      ) : (
        <>
          {(items as Record<string, unknown>[]).map((it, i) => (
            <div key={String(it.id ?? `new-${i}`)} className="grid gap-2 rounded-md border p-3 sm:grid-cols-2">
              {fields.map((f) => (
                <FieldInput
                  key={f.key}
                  id={`${section}-${i}-${f.key}`}
                  def={f}
                  value={it[f.key]}
                  onChange={(v) => setItems(items.map((x, j) => (j === i ? { ...(x as object), [f.key]: v } : x)))}
                />
              ))}
              <div className="flex justify-end sm:col-span-2">
                <Button variant="ghost" size="sm" onClick={() => setItems(items.filter((_, j) => j !== i))}><Trash2 /> Remove</Button>
              </div>
            </div>
          ))}
          <Button variant="outline" size="sm" className="justify-self-start" onClick={() => setItems([...items, blankItem(fields)])}><Plus /> Add item</Button>
        </>
      )}
      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={onDone} disabled={edit.isPending}>Cancel</Button>
        <Button loading={edit.isPending} onClick={save}>Save</Button>
      </div>
    </div>
  )
}

function FieldInput({ id, def, value, onChange }: { id: string; def: FieldDef; value: unknown; onChange: (v: unknown) => void }) {
  const wide = def.kind === 'long' ? 'sm:col-span-2' : ''
  return (
    <FormField id={id} label={def.unit ? `${def.label} (${def.unit}, estimate)` : def.label} className={wide}>
      {def.kind === 'long' ? (
        <Textarea id={id} rows={2} value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} />
      ) : def.kind === 'enum' ? (
        <Select value={String(value)} onValueChange={onChange}>
          <SelectTrigger id={id}><SelectValue /></SelectTrigger>
          <SelectContent>{def.options!.map((o) => <SelectItem key={o} value={o}>{o}</SelectItem>)}</SelectContent>
        </Select>
      ) : (
        <Input id={id} type={def.kind === 'number' ? 'number' : 'text'} min={0} step="any" value={String(value ?? '')} onChange={(e) => onChange(e.target.value)} />
      )}
    </FormField>
  )
}

// --- convert --------------------------------------------------------------------
function ConvertDialog({ req }: { req: Requirement }) {
  const { orgId, can } = useWorkspaceInfo()
  const navigate = useNavigate()
  const convert = useConvertRequirement(orgId)
  const clients = useClients(orgId, { page_size: 100 }, can('clients.view'))
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(req.title)
  const [key, setKey] = useState('')
  const [client, setClient] = useState(req.client?.id ?? NONE)
  const [start, setStart] = useState('')
  const [due, setDue] = useState('')
  const [withMilestones, setWithMilestones] = useState(true)
  const [withTasks, setWithTasks] = useState(true)
  const tasks = keptCount(req.analysis.tasks, req.decisions.tasks)
  const milestones = keptCount(req.analysis.milestones, req.decisions.milestones)

  const submit = async () => {
    try {
      const res = await convert.mutateAsync({
        id: req.id,
        body: {
          confirm: true,
          name: name.trim(),
          key: key.trim(),
          client_id: client === NONE ? null : client,
          start_date: start || null,
          due_date: due || null,
          include_milestones: withMilestones,
          include_tasks: withTasks,
        },
      })
      toast.success(`Created ${res.key} with ${res.tasks} tasks and ${res.milestones} milestones`)
      setOpen(false)
      navigate(`/app/projects/${res.project_id}`)
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}><FolderPlus /> Turn into a project</Button>
      <Dialog open={open} onOpenChange={(o) => !convert.isPending && setOpen(o)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create a project from this analysis?</DialogTitle>
            <DialogDescription>
              Nothing is created until you press Create project. Rejected items are left out. Tasks start in the backlog, unassigned.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            <div className="grid grid-cols-[1fr_120px] gap-3">
              <FormField id="cv-name" label="Project name"><Input id="cv-name" value={name} maxLength={160} onChange={(e) => setName(e.target.value)} /></FormField>
              <FormField id="cv-key" label="Key" hint="Optional"><Input id="cv-key" value={key} maxLength={6} onChange={(e) => setKey(e.target.value.toUpperCase())} placeholder="AUTO" /></FormField>
            </div>
            {can('clients.view') && (
              <FormField id="cv-client" label="Client">
                <Select value={client} onValueChange={setClient}>
                  <SelectTrigger id="cv-client"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value={NONE}>Internal project</SelectItem>
                    {clients.data?.results.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                  </SelectContent>
                </Select>
              </FormField>
            )}
            <div className="grid grid-cols-2 gap-3">
              <FormField id="cv-start" label="Start date" hint="Milestone dates count from here"><Input id="cv-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></FormField>
              <FormField id="cv-due" label="Due date"><Input id="cv-due" type="date" value={due} onChange={(e) => setDue(e.target.value)} /></FormField>
            </div>
            <div className="grid gap-2">
              <Label className="flex items-center gap-2 font-normal">
                <Checkbox checked={withMilestones} onCheckedChange={(v) => setWithMilestones(v === true)} /> Add {milestones} milestones
              </Label>
              <Label className="flex items-center gap-2 font-normal">
                <Checkbox checked={withTasks} onCheckedChange={(v) => setWithTasks(v === true)} /> Add {tasks} tasks
              </Label>
            </div>
            <p className="text-xs text-muted-foreground">Phase lengths and hours come from the analysis and are estimates, not commitments.</p>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)} disabled={convert.isPending}>Cancel</Button>
            <Button loading={convert.isPending} onClick={submit} disabled={!name.trim()}>Create project</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

