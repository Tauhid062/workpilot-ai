import { CheckCircle2, Copy, Mail, PenLine, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { DemoModeNotice, EngineBadge } from '@/components/ai/ai-bits'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { EmailSendPanel } from '@/components/integrations/email-send-panel'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { useApproveDraft, useDeleteDraft, useDrafts, useGenerateDraft, useSaveDraft } from '@/features/ai/api'
import { DRAFT_KIND_LABEL, DRAFT_KINDS, TONES } from '@/features/ai/labels'
import { useClients } from '@/features/clients/api'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { CommunicationDraft, DraftKind, DraftTone } from '@/types/ai'

const NONE = '__none__'
const NEEDS_SOURCE: DraftKind[] = ['rewrite', 'meeting_notes']

export function CommunicationPage() {
  const { orgId } = useWorkspaceInfo()
  const drafts = useDrafts(orgId)
  const [selected, setSelected] = useState<string | null>(null)
  const current = drafts.data?.results.find((d) => d.id === selected) ?? null

  return (
    <div>
      <PageHeader title="Communication drafts" description="Draft client emails, updates, agendas and summaries from your project data. You edit and approve every draft; nothing is sent from here." />
      <DemoModeNotice orgId={orgId} />
      <div className="grid gap-6 xl:grid-cols-[380px_minmax(0,1fr)]">
        <div className="space-y-6">
          <DraftForm onCreated={setSelected} />
          <Card>
            <CardHeader><CardTitle>Your drafts</CardTitle><CardDescription>Only you can see these.</CardDescription></CardHeader>
            <CardContent className="pt-0">
              {drafts.isLoading ? (
                <div className="space-y-2">{[0, 1].map((i) => <Skeleton key={i} className="h-12" />)}</div>
              ) : drafts.isError ? (
                <ErrorState message={errorMessage(drafts.error)} onRetry={() => drafts.refetch()} className="py-6" />
              ) : drafts.data!.results.length === 0 ? (
                <p className="py-3 text-sm text-muted-foreground">No drafts yet.</p>
              ) : (
                <ul className="-mx-2 space-y-0.5">
                  {drafts.data!.results.map((d) => (
                    <li key={d.id}>
                      <button
                        type="button"
                        onClick={() => setSelected(d.id)}
                        className={cn('block w-full rounded-md px-2 py-2 text-left hover:bg-muted', d.id === selected && 'bg-muted')}
                      >
                        <span className="block truncate text-sm font-medium">{d.subject || DRAFT_KIND_LABEL[d.kind]}</span>
                        <span className="mt-0.5 block text-xs text-muted-foreground">
                          {DRAFT_KIND_LABEL[d.kind]} · {d.status === 'approved' ? 'Approved' : 'Draft'}{d.project && ` · ${d.project.key}`}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
        {current ? (
          <DraftEditor key={current.id + current.updated_at} draft={current} onDeleted={() => setSelected(null)} />
        ) : (
          <Card><EmptyState icon={PenLine} title="No draft open" description="Generate a draft, or open one from your list." /></Card>
        )}
      </div>
    </div>
  )
}

function DraftForm({ onCreated }: { onCreated: (id: string) => void }) {
  const { orgId, can } = useWorkspaceInfo()
  const generate = useGenerateDraft(orgId)
  const projects = useProjects(orgId, { page_size: 100, ordering: 'name' })
  const clients = useClients(orgId, { page_size: 100 }, can('clients.view'))
  const [kind, setKind] = useState<DraftKind>('client_update')
  const [tone, setTone] = useState<DraftTone>('professional')
  const [project, setProject] = useState(NONE)
  const [client, setClient] = useState(NONE)
  const [recipient, setRecipient] = useState('')
  const [instructions, setInstructions] = useState('')
  const [source, setSource] = useState('')
  const [error, setError] = useState<string>()
  const needsSource = NEEDS_SOURCE.includes(kind)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (needsSource && !source.trim()) return setError(kind === 'rewrite' ? 'Paste the message to rewrite.' : 'Paste the meeting notes.')
    setError(undefined)
    try {
      const d = await generate.mutateAsync({
        kind, tone, recipient_name: recipient.trim(), instructions, source_text: source,
        project_id: project === NONE ? null : project, client_id: client === NONE ? null : client,
      })
      onCreated(d.id)
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }

  return (
    <Card>
      <CardHeader><CardTitle>New draft</CardTitle></CardHeader>
      <CardContent className="pt-0">
        <form onSubmit={submit} className="grid gap-3">
          <FormField id="cm-kind" label="What to write" hint={DRAFT_KINDS.find((k) => k.value === kind)?.hint}>
            <Select value={kind} onValueChange={(v) => setKind(v as DraftKind)}>
              <SelectTrigger id="cm-kind"><SelectValue /></SelectTrigger>
              <SelectContent>{DRAFT_KINDS.map((k) => <SelectItem key={k.value} value={k.value}>{k.label}</SelectItem>)}</SelectContent>
            </Select>
          </FormField>
          <FormField id="cm-tone" label="Tone">
            <Select value={tone} onValueChange={(v) => setTone(v as DraftTone)}>
              <SelectTrigger id="cm-tone"><SelectValue /></SelectTrigger>
              <SelectContent>{TONES.map((t) => <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>)}</SelectContent>
            </Select>
          </FormField>
          <FormField id="cm-project" label="Project" hint="Its real progress, milestones and overdue work are used as facts.">
            <Select value={project} onValueChange={setProject}>
              <SelectTrigger id="cm-project"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE}>No project</SelectItem>
                {projects.data?.results.map((p) => <SelectItem key={p.id} value={p.id}>{p.key} · {p.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </FormField>
          {can('clients.view') && (
            <FormField id="cm-client" label="Client">
              <Select value={client} onValueChange={setClient}>
                <SelectTrigger id="cm-client"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>No client</SelectItem>
                  {clients.data?.results.map((c) => <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
          )}
          <FormField id="cm-to" label="Recipient name" hint="Optional">
            <Input id="cm-to" value={recipient} maxLength={120} onChange={(e) => setRecipient(e.target.value)} />
          </FormField>
          {needsSource && (
            <FormField id="cm-source" label={kind === 'rewrite' ? 'Message to rewrite' : 'Meeting notes'} error={error}>
              <Textarea id="cm-source" rows={5} maxLength={20000} value={source} onChange={(e) => setSource(e.target.value)} aria-invalid={!!error} />
            </FormField>
          )}
          <FormField id="cm-instr" label="Anything to include" hint="Optional">
            <Textarea id="cm-instr" rows={3} maxLength={10000} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Mention the staging link is ready for review" />
          </FormField>
          <Button type="submit" loading={generate.isPending}><PenLine /> Write draft</Button>
        </form>
      </CardContent>
    </Card>
  )
}

function DraftEditor({ draft, onDeleted }: { draft: CommunicationDraft; onDeleted: () => void }) {
  const { orgId, can } = useWorkspaceInfo()
  const save = useSaveDraft(orgId)
  const approve = useApproveDraft(orgId)
  const remove = useDeleteDraft(orgId)
  const [subject, setSubject] = useState(draft.subject)
  const [body, setBody] = useState(draft.body)
  const dirty = subject !== draft.subject || body !== draft.body
  const approved = draft.status === 'approved' && !dirty

  const doSave = async () => {
    try {
      await save.mutateAsync({ id: draft.id, subject, body })
      toast.success('Draft saved. Approve it again before you use it.')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }
  const doApprove = async () => {
    try {
      if (dirty) await save.mutateAsync({ id: draft.id, subject, body })
      await approve.mutateAsync(draft.id)
      toast.success('Draft approved')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(subject ? `${subject}\n\n${body}` : body)
      toast.success('Copied')
    } catch {
      toast.error("Your browser didn't allow copying. Select the text and copy it yourself.")
    }
  }
  const mailto = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
        <div className="space-y-1.5">
          <CardTitle>{DRAFT_KIND_LABEL[draft.kind]}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <EngineBadge meta={draft} />
            <Badge variant="neutral" className="capitalize">{draft.tone}</Badge>
            {approved ? <Badge variant="success"><CheckCircle2 className="size-3" /> Approved</Badge> : <Badge variant="outline">Not approved</Badge>}
            {draft.project && <span className="text-xs text-muted-foreground">{draft.project.key} · {draft.project.name}</span>}
          </div>
        </div>
        <ConfirmDialog
          trigger={<Button variant="ghost" size="icon" aria-label="Delete draft"><Trash2 /></Button>}
          title="Delete this draft?"
          description="It's removed from your drafts."
          confirmLabel="Delete"
          onConfirm={() => remove.mutateAsync(draft.id).then(() => { toast.success('Draft deleted'); onDeleted() }, (e) => { toast.error(errorMessage(e)); throw e })}
        />
      </CardHeader>
      <CardContent className="grid gap-4 pt-0">
        <FormField id="dr-subject" label="Subject">
          <Input id="dr-subject" value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} />
        </FormField>
        <FormField id="dr-body" label="Message" hint="Edit anything. Check names, dates and numbers before you send it.">
          <Textarea id="dr-body" rows={16} value={body} onChange={(e) => setBody(e.target.value)} className="font-[inherit] leading-relaxed" />
        </FormField>
        {draft.key_points.length > 0 && (
          <div className="rounded-md bg-muted/60 px-3 py-2 text-sm">
            <p className="mb-1 text-xs font-medium text-muted-foreground">Facts used</p>
            <ul className="list-disc space-y-0.5 pl-5">{draft.key_points.map((k, i) => <li key={i}>{k}</li>)}</ul>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-end gap-2">
          {dirty && <Button variant="outline" loading={save.isPending} onClick={doSave}>Save edits</Button>}
          {!approved && <Button loading={approve.isPending} onClick={doApprove}><CheckCircle2 /> Approve</Button>}
          {approved && (
            <>
              <Button variant="outline" onClick={copy}><Copy /> Copy</Button>
              <Button variant="outline" asChild><a href={mailto}><Mail /> Open in email app</a></Button>
            </>
          )}
        </div>
        <p className="text-right text-xs text-muted-foreground">
          {approved ? 'Approved. Copy it, open it in your email app, or send it from here.' : 'Approve the draft to copy it, open it in your email app or send it.'}
        </p>
        {approved && can('email.send') && <EmailSendPanel orgId={orgId} draftId={draft.id} />}
      </CardContent>
    </Card>
  )
}
