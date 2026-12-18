import { ArrowLeft, Check, Download, FileText, Pencil, Plus, Receipt, Send, Sparkles, Trash2, Undo2, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { useClients } from '@/features/clients/api'
import { useGenerateProposal, useInvoiceFromProposal, useProposal, useProposalAction, useProposals, useSaveProposal } from '@/features/finance/api'
import { PROPOSAL_STATUS, invoicePath, proposalPath } from '@/features/finance/labels'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { formatDay } from '@/lib/dates'
import { downloadFile } from '@/lib/download'
import { errorMessage } from '@/lib/errors'
import { formatMoney } from '@/lib/money'
import { ApiError, api } from '@/services/api'
import type { Proposal } from '@/types/finance'

export function ProposalsPage() {
  const { orgId, can, isClient } = useWorkspaceInfo()
  const navigate = useNavigate()
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const proposals = useProposals(orgId, { status: status || undefined, page })
  const manage = can('proposals.manage')

  return (
    <div>
      <PageHeader
        title="Proposals"
        description={isClient ? 'Proposals sent to you. Open one to accept or decline it.' : 'Draft proposals (with AI help if you like), send them and turn accepted ones into invoices.'}
        actions={manage && <Button onClick={() => setCreating(true)}><Plus /> New proposal</Button>}
      />
      <div className="mb-3">
        <NativeSelect aria-label="Status" className="w-44" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          <option value="">All statuses</option>
          {Object.entries(PROPOSAL_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </NativeSelect>
      </div>
      <Card>
        <CardContent className="p-0">
          {proposals.isLoading ? (
            <div className="space-y-2 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
          ) : proposals.isError ? (
            <ErrorState message={errorMessage(proposals.error)} onRetry={() => proposals.refetch()} />
          ) : proposals.data!.results.length === 0 ? (
            <EmptyState icon={FileText} title="No proposals" description={manage ? 'Start one from a client brief.' : 'Nothing has been sent to you yet.'} className="py-12" />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Proposal</TableHead>
                  {!isClient && <TableHead>Client</TableHead>}
                  <TableHead className="text-right">Total</TableHead>
                  <TableHead>Valid until</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {proposals.data!.results.map((p) => (
                  <TableRow key={p.id} className="cursor-pointer" onClick={() => navigate(proposalPath(isClient, p.id))}>
                    <TableCell>
                      <Link to={proposalPath(isClient, p.id)} onClick={(e) => e.stopPropagation()}>
                        <span className="mr-2 font-mono text-xs text-muted-foreground">{p.number}</span><span className="font-medium">{p.title}</span>
                      </Link>
                    </TableCell>
                    {!isClient && <TableCell>{p.client.name}</TableCell>}
                    <TableCell className="text-right tabular-nums">{formatMoney(p.total, p.currency)}</TableCell>
                    <TableCell className="text-muted-foreground">{p.valid_until ? formatDay(p.valid_until, { dateStyle: 'medium' }) : 'No date'}</TableCell>
                    <TableCell><Badge variant={PROPOSAL_STATUS[p.status].tone}>{PROPOSAL_STATUS[p.status].label}</Badge></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      {proposals.data && <Pagination page={page} count={proposals.data.count} onPage={setPage} />}
      {creating && <NewProposalDialog orgId={orgId} onClose={() => setCreating(false)} onCreated={(id) => navigate(`/app/proposals/${id}`)} />}
    </div>
  )
}

function NewProposalDialog({ orgId, onClose, onCreated }: { orgId: string; onClose: () => void; onCreated: (id: string) => void }) {
  const clients = useClients(orgId, { page_size: 100 })
  const [client, setClient] = useState('')
  const [project, setProject] = useState('')
  const [title, setTitle] = useState('')
  const [brief, setBrief] = useState('')
  const [budget, setBudget] = useState('')
  const [currency, setCurrency] = useState('USD')
  const projects = useProjects(orgId, { page_size: 100, client: client || undefined })
  const generate = useGenerateProposal(orgId)
  const save = useSaveProposal(orgId)
  const busy = generate.isPending || save.isPending

  const fail = (err: unknown) => {
    const f = err instanceof ApiError ? err.fieldErrors() : {}
    toast.error(Object.values(f)[0] ?? errorMessage(err))
  }
  const withAI = () =>
    generate.mutate({ client, project: project || null, brief, budget: budget || null, currency }, {
      onSuccess: (p) => { toast.success(p.is_demo ? 'Draft ready (demo AI: check every line)' : 'Draft ready. Check it before sending.'); onCreated(p.id) },
      onError: fail,
    })
  const blank = () =>
    save.mutate({ body: { client, project: project || null, title: title || 'Proposal', summary: brief, currency } }, {
      onSuccess: (p) => onCreated(p.id),
      onError: fail,
    })

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>New proposal</DialogTitle>
          <DialogDescription>Write it yourself, or let AI draft scope, timeline and pricing from the brief. Either way it stays a draft until you send it.</DialogDescription>
        </DialogHeader>
        <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); withAI() }}>
          <div className="grid gap-3 sm:grid-cols-2">
            <FormField id="prop-client" label="Client">
              <NativeSelect id="prop-client" required value={client} onChange={(e) => { setClient(e.target.value); setProject('') }}>
                <option value="">Choose a client</option>
                {clients.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </NativeSelect>
            </FormField>
            <FormField id="prop-project" label="Project (optional)">
              <NativeSelect id="prop-project" value={project} onChange={(e) => setProject(e.target.value)}>
                <option value="">No project</option>
                {projects.data?.results.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </NativeSelect>
            </FormField>
          </div>
          <FormField id="prop-title" label="Title (for a blank proposal)"><Input id="prop-title" value={title} onChange={(e) => setTitle(e.target.value)} /></FormField>
          <FormField id="prop-brief" label="Brief" hint="What the client wants, in a few lines.">
            <Textarea id="prop-brief" rows={4} value={brief} onChange={(e) => setBrief(e.target.value)} />
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField id="prop-budget" label="Budget (optional)"><Input id="prop-budget" type="number" min="0" step="0.01" value={budget} onChange={(e) => setBudget(e.target.value)} /></FormField>
            <FormField id="prop-currency" label="Currency"><Input id="prop-currency" maxLength={3} value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} /></FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" disabled={busy || !client} onClick={blank}>Start blank</Button>
            <Button type="submit" disabled={busy || !client}><Sparkles /> {generate.isPending ? 'Drafting…' : 'Draft with AI'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function ProposalDetailPage() {
  const { proposalId } = useParams()
  const { orgId, can, isClient } = useWorkspaceInfo()
  const navigate = useNavigate()
  const proposal = useProposal(orgId, proposalId)
  const act = useProposalAction(orgId)
  const toInvoice = useInvoiceFromProposal(orgId)
  const [editing, setEditing] = useState(false)
  const [deciding, setDeciding] = useState<null | boolean>(null)
  const manage = can('proposals.manage')

  if (proposal.isLoading) return <Skeleton className="h-96" />
  if (proposal.isError || !proposal.data) return <ErrorState message={errorMessage(proposal.error)} onRetry={() => proposal.refetch()} />
  const p = proposal.data
  const run = (action: 'send' | 'withdraw', done: string) =>
    act.mutateAsync({ id: p.id, action }).then(() => toast.success(done), (e) => { toast.error(errorMessage(e)); throw e })

  return (
    <div>
      <Button variant="ghost" size="sm" className="mb-2 -ml-2" asChild><Link to="/app/proposals"><ArrowLeft /> Proposals</Link></Button>
      <PageHeader
        title={p.title}
        description={<>{p.number} · {p.client.name}{p.project && ` · ${p.project.name}`}</>}
        actions={
          <>
            <Button variant="outline" onClick={() => downloadFile(`/organizations/${orgId}/proposals/${p.id}/pdf/`, `${p.number}.pdf`).catch((e) => toast.error(errorMessage(e)))}><Download /> PDF</Button>
            {manage && p.status === 'draft' && <Button variant="outline" onClick={() => setEditing(true)}><Pencil /> Edit</Button>}
            {manage && p.status === 'draft' && (
              <ConfirmDialog
                trigger={<Button><Send /> Send to client</Button>}
                title={`Send ${p.number} to ${p.client.name}?`}
                description="Their portal users can then read it and accept or decline it."
                confirmLabel="Send"
                destructive={false}
                onConfirm={() => run('send', 'Proposal sent')}
              />
            )}
            {manage && p.status === 'sent' && (
              <ConfirmDialog
                trigger={<Button variant="outline"><Undo2 /> Withdraw</Button>}
                title="Withdraw this proposal?"
                description="The client can no longer accept it."
                confirmLabel="Withdraw"
                onConfirm={() => run('withdraw', 'Proposal withdrawn')}
              />
            )}
            {can('invoices.manage') && p.status === 'accepted' && (
              <Button
                disabled={toInvoice.isPending}
                onClick={() => toInvoice.mutate(p.id, {
                  onSuccess: (inv) => { toast.success(`Draft invoice ${inv.number} created`); navigate(invoicePath(false, inv.id)) },
                  onError: (e) => toast.error(errorMessage(e)),
                })}
              ><Receipt /> Create invoice</Button>
            )}
            {manage && p.status === 'draft' && (
              <ConfirmDialog
                trigger={<Button variant="ghost" size="icon" aria-label="Delete draft"><Trash2 /></Button>}
                title="Delete this draft?"
                description="This can't be undone."
                confirmLabel="Delete"
                onConfirm={() => api(`/organizations/${orgId}/proposals/${p.id}/`, { method: 'DELETE' }).then(() => { toast.success('Draft deleted'); navigate('/app/proposals') }, (e) => { toast.error(errorMessage(e)); throw e })}
              />
            )}
            {isClient && p.status === 'sent' && (
              <>
                <Button variant="outline" onClick={() => setDeciding(false)}><X /> Decline</Button>
                <Button onClick={() => setDeciding(true)}><Check /> Accept</Button>
              </>
            )}
          </>
        }
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <Badge variant={PROPOSAL_STATUS[p.status].tone}>{PROPOSAL_STATUS[p.status].label}</Badge>
        {p.valid_until && <Badge variant="outline">Valid until {formatDay(p.valid_until, { dateStyle: 'medium' })}</Badge>}
        {p.ai_generated && !isClient && <Badge variant="outline">{p.is_demo ? 'Drafted by demo AI' : `Drafted with AI (${p.model_name})`}</Badge>}
        {p.decided_by && <Badge variant="outline">{PROPOSAL_STATUS[p.status].label} by {p.decided_by.full_name}</Badge>}
      </div>
      {p.client_note && <p className="mb-4 rounded-lg border px-3 py-2 text-sm"><span className="font-medium">Client note:</span> {p.client_note}</p>}

      <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-4">
          {(p.summary || p.scope) && (
            <Card>
              <CardContent className="space-y-3 py-4 text-sm">
                {p.summary && <p className="whitespace-pre-wrap">{p.summary}</p>}
                {p.scope && <div><h3 className="mb-1 text-xs font-medium text-muted-foreground">Scope</h3><p className="whitespace-pre-wrap">{p.scope}</p></div>}
              </CardContent>
            </Card>
          )}
          {p.deliverables.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Deliverables</CardTitle></CardHeader>
              <CardContent className="pt-0">
                <ul className="space-y-2 text-sm">{p.deliverables.map((d, i) => <li key={i}><p className="font-medium">{d.title}</p>{d.description && <p className="text-muted-foreground">{d.description}</p>}</li>)}</ul>
              </CardContent>
            </Card>
          )}
          {p.timeline.length > 0 && (
            <Card>
              <CardHeader><CardTitle>Timeline</CardTitle></CardHeader>
              <CardContent className="pt-0">
                <ol className="space-y-2 text-sm">{p.timeline.map((t, i) => <li key={i}><span className="font-medium">{t.phase}</span> <span className="text-muted-foreground">· {t.duration_weeks} week{t.duration_weeks === 1 ? '' : 's'}</span>{t.description && <p className="text-muted-foreground">{t.description}</p>}</li>)}</ol>
              </CardContent>
            </Card>
          )}
          {p.terms && <Card><CardHeader><CardTitle>Terms</CardTitle></CardHeader><CardContent className="pt-0 text-sm whitespace-pre-wrap">{p.terms}</CardContent></Card>}
        </div>
        <Card className="h-fit">
          <CardHeader><CardTitle>Pricing</CardTitle></CardHeader>
          <CardContent className="pt-0">
            {p.pricing.length === 0 ? (
              <p className="text-sm text-muted-foreground">No pricing yet.</p>
            ) : (
              <Table>
                <TableHeader><TableRow><TableHead>Item</TableHead><TableHead className="text-right">Amount</TableHead></TableRow></TableHeader>
                <TableBody>
                  {p.pricing.map((it, i) => (
                    <TableRow key={i}>
                      <TableCell>{it.description}<span className="block text-xs text-muted-foreground">{Number(it.quantity)} × {formatMoney(it.unit_price, p.currency)}</span></TableCell>
                      <TableCell className="text-right tabular-nums">{formatMoney(Number(it.quantity) * Number(it.unit_price), p.currency)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            <p className="mt-3 flex justify-between text-sm font-semibold"><span>Total</span><span>{formatMoney(p.total, p.currency)}</span></p>
          </CardContent>
        </Card>
      </div>
      {editing && <EditProposalDialog orgId={orgId} proposal={p} onClose={() => setEditing(false)} />}
      {deciding !== null && <DecideDialog orgId={orgId} proposal={p} accept={deciding} onClose={() => setDeciding(null)} />}
    </div>
  )
}

function DecideDialog({ orgId, proposal, accept, onClose }: { orgId: string; proposal: Proposal; accept: boolean; onClose: () => void }) {
  const act = useProposalAction(orgId)
  const [note, setNote] = useState('')
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{accept ? 'Accept' : 'Decline'} {proposal.number}?</DialogTitle>
          <DialogDescription>
            {accept ? `You're agreeing to the scope and the total of ${formatMoney(proposal.total, proposal.currency)}. The team is told straight away.` : 'The team is told, along with your note.'}
          </DialogDescription>
        </DialogHeader>
        <FormField id="decide-note" label="Note (optional)"><Textarea id="decide-note" rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></FormField>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Back</Button>
          <Button
            variant={accept ? 'default' : 'destructive'}
            disabled={act.isPending}
            onClick={() => act.mutate({ id: proposal.id, action: 'decide', body: { accept, note } }, {
              onSuccess: () => { toast.success(accept ? 'Proposal accepted' : 'Proposal declined'); onClose() },
              onError: (e) => toast.error(errorMessage(e)),
            })}
          >{accept ? 'Accept proposal' : 'Decline proposal'}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

type Row = { description: string; quantity: string; unit_price: string }

function EditProposalDialog({ orgId, proposal, onClose }: { orgId: string; proposal: Proposal; onClose: () => void }) {
  const save = useSaveProposal(orgId)
  const [form, setForm] = useState({ title: proposal.title, summary: proposal.summary, scope: proposal.scope, terms: proposal.terms, valid_until: proposal.valid_until ?? '' })
  const [rows, setRows] = useState<Row[]>(proposal.pricing.map((r) => ({ description: r.description, quantity: String(r.quantity), unit_price: String(r.unit_price) })))
  const setRow = (i: number, k: keyof Row, v: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    save.mutate({ id: proposal.id, body: { ...form, valid_until: form.valid_until || null, pricing: rows.filter((r) => r.description.trim()) } }, {
      onSuccess: () => { toast.success('Proposal saved'); onClose() },
      onError: (err) => { const f = err instanceof ApiError ? err.fieldErrors() : {}; toast.error(Object.values(f)[0] ?? errorMessage(err)) },
    })
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader><DialogTitle>Edit proposal</DialogTitle><DialogDescription>Only drafts can be edited.</DialogDescription></DialogHeader>
        <form onSubmit={submit} className="grid gap-3">
          <FormField id="ep-title" label="Title"><Input id="ep-title" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></FormField>
          <FormField id="ep-summary" label="Summary"><Textarea id="ep-summary" rows={3} value={form.summary} onChange={(e) => setForm({ ...form, summary: e.target.value })} /></FormField>
          <FormField id="ep-scope" label="Scope"><Textarea id="ep-scope" rows={3} value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} /></FormField>
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Pricing</legend>
            {rows.map((r, i) => (
              <div key={i} className="grid grid-cols-[1fr_5rem_7rem_2rem] gap-2">
                <Input aria-label={`Price line ${i + 1} description`} value={r.description} onChange={(e) => setRow(i, 'description', e.target.value)} />
                <Input aria-label={`Price line ${i + 1} quantity`} type="number" min="0.01" step="0.01" value={r.quantity} onChange={(e) => setRow(i, 'quantity', e.target.value)} />
                <Input aria-label={`Price line ${i + 1} unit price`} type="number" min="0" step="0.01" value={r.unit_price} onChange={(e) => setRow(i, 'unit_price', e.target.value)} />
                <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remove price line ${i + 1}`} onClick={() => setRows(rows.filter((_, j) => j !== i))}><X /></Button>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" className="w-fit" onClick={() => setRows([...rows, { description: '', quantity: '1', unit_price: '0' }])}><Plus /> Add line</Button>
          </fieldset>
          <FormField id="ep-terms" label="Terms"><Textarea id="ep-terms" rows={2} value={form.terms} onChange={(e) => setForm({ ...form, terms: e.target.value })} /></FormField>
          <FormField id="ep-valid" label="Valid until"><Input id="ep-valid" type="date" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} /></FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" disabled={save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
