import { motion } from 'framer-motion'
import { Link } from 'react-router'
import { Diamond, FolderKanban, MessageSquarePlus, Send } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Textarea } from '@/components/ui/textarea'
import { ActivityFeed } from '@/components/work/activity-feed'
import { DueDate, ProjectDot } from '@/components/work/bits'
import { usePortal, useSubmitRequest } from '@/features/clients/api'
import { useInvoices, useProposals } from '@/features/finance/api'
import { INVOICE_STATUS, invoicePath, proposalPath } from '@/features/finance/labels'
import { formatMoney } from '@/lib/money'
import { Badge } from '@/components/ui/badge'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { useAuthStore } from '@/store/auth'
import type { ClientRequest, Portal } from '@/types/work'
import { REQUEST_KIND_LABEL, RequestList } from './clients'
import { ProjectCard } from './projects'

/** What a client sees: their projects, what's coming, what changed, and their requests. */
export function PortalPage() {
  const { orgId, workspace, can } = useWorkspaceInfo()
  const user = useAuthStore((s) => s.user)!
  const portal = usePortal(orgId)
  const [asking, setAsking] = useState(false)
  const canSubmit = can('requests.submit')

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        title={`Welcome, ${user.full_name.split(' ')[0]}`}
        description={`Your work with ${workspace.organization.name}.`}
        actions={canSubmit && portal.data && portal.data.accounts.length > 0 && <Button onClick={() => setAsking(true)}><MessageSquarePlus /> New request</Button>}
      />
      {portal.isError ? (
        <Card><ErrorState message={errorMessage(portal.error)} onRetry={() => portal.refetch()} /></Card>
      ) : portal.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2"><Skeleton className="h-44" /><Skeleton className="h-44" /></div>
      ) : portal.data!.accounts.length === 0 ? (
        <Card>
          <EmptyState
            icon={FolderKanban}
            title="Your portal isn't set up yet"
            description={`Ask your contact at ${workspace.organization.name} to link your login to your client account.`}
          />
        </Card>
      ) : (
        <PortalBody data={portal.data!} />
      )}
      {asking && portal.data && <RequestDialog portal={portal.data} onClose={() => setAsking(false)} />}
    </motion.div>
  )
}

function PortalBody({ data }: { data: Portal }) {
  return (
    <div className="space-y-6">
      <section>
        <h2 className="mb-3 text-sm font-semibold">Projects</h2>
        {data.projects.length === 0 ? (
          <Card><CardContent className="text-sm text-muted-foreground">No projects yet.</CardContent></Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{data.projects.map((p) => <ProjectCard key={p.id} project={p} />)}</div>
        )}
      </section>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>Coming up</CardTitle></CardHeader>
          <CardContent>
            {data.milestones.length === 0 ? (
              <p className="text-sm text-muted-foreground">No open milestones.</p>
            ) : (
              <ul className="space-y-3">
                {data.milestones.map((m) => (
                  <li key={m.id} className="flex items-start gap-2.5">
                    <Diamond className="mt-0.5 size-4 shrink-0 text-warning" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{m.title}</p>
                      <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><ProjectDot color={m.project.color} className="size-2" />{m.project.name}</p>
                    </div>
                    <DueDate date={m.due_date} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Your requests</CardTitle></CardHeader>
          <CardContent><RequestList requests={data.requests} /></CardContent>
        </Card>
      </div>
      <PortalMoney />
      <Card>
        <CardHeader><CardTitle>Recent updates</CardTitle></CardHeader>
        <CardContent><ActivityFeed items={data.activity} showProject emptyText="Updates on your projects will appear here." /></CardContent>
      </Card>
    </div>
  )
}

/** Proposals waiting on the client's decision and invoices with a balance, straight from the server. */
function PortalMoney() {
  const { orgId } = useWorkspaceInfo()
  const proposals = useProposals(orgId, { status: 'sent' })
  const invoices = useInvoices(orgId)
  const open = (invoices.data?.results ?? []).filter((i) => ['sent', 'partially_paid', 'overdue'].includes(i.status))
  const waiting = proposals.data?.results ?? []
  if (proposals.isLoading || invoices.isLoading) return null
  if (proposals.isError || invoices.isError) {
    return <Card><CardContent className="text-sm text-muted-foreground">Couldn't load your proposals and invoices. <Link className="underline" to="/app/invoices">Open invoices</Link></CardContent></Card>
  }
  if (open.length === 0 && waiting.length === 0) return null
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader><CardTitle>Proposals for you</CardTitle></CardHeader>
        <CardContent>
          {waiting.length === 0 ? <p className="text-sm text-muted-foreground">Nothing waiting on you.</p> : (
            <ul className="space-y-2">
              {waiting.map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-3 text-sm">
                  <Link to={proposalPath(true, p.id)} className="min-w-0 truncate font-medium hover:underline">{p.number} · {p.title}</Link>
                  <span className="shrink-0 text-muted-foreground">{formatMoney(p.total, p.currency)}</span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle>Invoices to pay</CardTitle></CardHeader>
        <CardContent>
          {open.length === 0 ? <p className="text-sm text-muted-foreground">No open invoices.</p> : (
            <ul className="space-y-2">
              {open.map((i) => (
                <li key={i.id} className="flex items-center justify-between gap-3 text-sm">
                  <Link to={invoicePath(true, i.id)} className="min-w-0 truncate font-medium hover:underline">{i.number}</Link>
                  <span className="flex shrink-0 items-center gap-2">
                    <Badge variant={INVOICE_STATUS[i.status].tone}>{INVOICE_STATUS[i.status].label}</Badge>
                    {formatMoney(i.balance_due, i.currency)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

const NO_PROJECT = '__none__'

function RequestDialog({ portal, onClose }: { portal: Portal; onClose: () => void }) {
  const { orgId } = useWorkspaceInfo()
  const submit = useSubmitRequest(orgId)
  const [client, setClient] = useState(portal.accounts[0].id)
  const [project, setProject] = useState(NO_PROJECT)
  const [kind, setKind] = useState<ClientRequest['kind']>('change')
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState<string>()
  const projects = portal.projects.filter((p) => p.client?.id === client)

  const send = (e: React.FormEvent) => {
    e.preventDefault()
    if (!title.trim()) return setError('Add a short title.')
    submit.mutate(
      { client, project: project === NO_PROJECT ? null : project, kind, title: title.trim(), description: description.trim() },
      {
        onSuccess: () => {
          toast.success('Request sent to the team')
          onClose()
        },
        onError: (err) => setError(errorMessage(err)),
      },
    )
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New request</DialogTitle>
          <DialogDescription>The team gets your request and answers it here.</DialogDescription>
        </DialogHeader>
        <form onSubmit={send} className="grid gap-4" noValidate>
          {portal.accounts.length > 1 && (
            <FormField id="r-client" label="Account">
              <Select value={client} onValueChange={(v) => { setClient(v); setProject(NO_PROJECT) }}>
                <SelectTrigger id="r-client"><SelectValue /></SelectTrigger>
                <SelectContent>{portal.accounts.map((a) => <SelectItem key={a.id} value={a.id}>{a.name}</SelectItem>)}</SelectContent>
              </Select>
            </FormField>
          )}
          <div className="grid grid-cols-2 gap-3">
            <FormField id="r-kind" label="Type">
              <Select value={kind} onValueChange={(v) => setKind(v as ClientRequest['kind'])}>
                <SelectTrigger id="r-kind"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {(Object.keys(REQUEST_KIND_LABEL) as ClientRequest['kind'][]).map((k) => <SelectItem key={k} value={k}>{REQUEST_KIND_LABEL[k]}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
            <FormField id="r-project" label="Project">
              <Select value={project} onValueChange={setProject}>
                <SelectTrigger id="r-project"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NO_PROJECT}>Not about one project</SelectItem>
                  {projects.map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </FormField>
          </div>
          <FormField id="r-title" label="Title" error={error}>
            <Input id="r-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} autoFocus />
          </FormField>
          <FormField id="r-desc" label="Details">
            <Textarea id="r-desc" value={description} onChange={(e) => setDescription(e.target.value)} rows={4} />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Cancel</Button>
            <Button type="submit" loading={submit.isPending}><Send /> Send request</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
