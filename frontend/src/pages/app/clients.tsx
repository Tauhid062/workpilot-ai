import { motion } from 'framer-motion'
import { ArrowLeft, Building2, Globe, Mail, MessageSquarePlus, MoreHorizontal, Pencil, Phone, Plus, Search, Trash2, UserRound } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { PageHeader } from '@/components/app/page-header'
import { Pagination } from '@/components/app/pagination'
import { EmptyState, ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Textarea } from '@/components/ui/textarea'
import { ClientFormDialog } from '@/components/work/client-form'
import { useAnswerRequest, useClient, useClientRequests, useClients, useDeleteClient } from '@/features/clients/api'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { useDebounced } from '@/hooks/use-debounced'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'
import type { ClientRequest } from '@/types/work'
import { ProjectCard } from './projects'

const ALL = 'all'
const STATUS_VARIANT = { lead: 'info', active: 'success', inactive: 'neutral' } as const
const STATUS_LABEL = { lead: 'Lead', active: 'Active', inactive: 'Inactive' }
export const REQUEST_KIND_LABEL: Record<ClientRequest['kind'], string> = {
  change: 'Change request',
  feature: 'Feature request',
  support: 'Support',
  project: 'New project',
}
const REQUEST_STATUS_VARIANT = { new: 'warning', accepted: 'success', declined: 'neutral' } as const

export function ClientsPage() {
  const { orgId, can } = useWorkspaceInfo()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState(ALL)
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const q = useDebounced(search, 250)
  const navigate = useNavigate()
  const clients = useClients(orgId, { search: q || undefined, status: status === ALL ? undefined : status, page, ordering: 'name' })
  const canManage = can('clients.manage')
  const filtered = !!q || status !== ALL

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <PageHeader
        title="Clients"
        description="The people and companies you deliver work for."
        actions={canManage && <Button onClick={() => setCreating(true)}><Plus /> Add client</Button>}
      />
      <div className="mb-4 flex flex-col gap-2 sm:flex-row">
        <div className="relative sm:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} placeholder="Search clients" className="pl-8" aria-label="Search clients" />
        </div>
        <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
          <SelectTrigger className="sm:w-40" aria-label="Filter by status"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>All statuses</SelectItem>
            <SelectItem value="lead">Lead</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <Card className="overflow-hidden p-0">
        {clients.isError ? (
          <ErrorState onRetry={() => clients.refetch()} />
        ) : clients.isLoading ? (
          <div className="space-y-2 p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-10 w-full" />)}</div>
        ) : clients.data!.results.length === 0 ? (
          <EmptyState
            icon={Building2}
            title={filtered ? 'No clients match' : 'No clients yet'}
            description={filtered ? 'Try another search or status.' : 'Add a client to link projects and open a client portal.'}
            action={!filtered && canManage && <Button onClick={() => setCreating(true)}><Plus /> Add client</Button>}
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Client</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Projects</TableHead>
                    <TableHead>Open requests</TableHead>
                    <TableHead>Portal</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {clients.data!.results.map((c) => (
                    <TableRow key={c.id} className="cursor-pointer" onClick={() => navigate(`/app/clients/${c.id}`)}>
                      <TableCell>
                        <Link to={`/app/clients/${c.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>{c.name}</Link>
                        <p className="text-xs text-muted-foreground">{[c.company, c.email].filter(Boolean).join(' · ')}</p>
                      </TableCell>
                      <TableCell><Badge variant={STATUS_VARIANT[c.status]}>{STATUS_LABEL[c.status]}</Badge></TableCell>
                      <TableCell className="text-sm">{c.active_project_count} active · {c.project_count} total</TableCell>
                      <TableCell>{c.open_request_count > 0 ? <Badge variant="warning">{c.open_request_count}</Badge> : <span className="text-sm text-muted-foreground">None</span>}</TableCell>
                      <TableCell>
                        {c.portal_users.length ? (
                          <span className="flex -space-x-1.5">
                            {c.portal_users.slice(0, 4).map((u) => (
                              <UserAvatar key={u.id} name={u.full_name} src={u.avatar_url || undefined} className="size-6 ring-2 ring-card" />
                            ))}
                          </span>
                        ) : (
                          <span className="text-sm text-muted-foreground">No access</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <Pagination page={page} count={clients.data!.count} onPage={setPage} />
          </>
        )}
      </Card>
      {canManage && <ClientFormDialog orgId={orgId} open={creating} onOpenChange={setCreating} onSaved={(c) => navigate(`/app/clients/${c.id}`)} />}
    </motion.div>
  )
}

export function ClientDetailPage() {
  const { clientId = '' } = useParams()
  const { orgId, can } = useWorkspaceInfo()
  const navigate = useNavigate()
  const client = useClient(orgId, clientId)
  const projects = useProjects(orgId, { client: clientId, page_size: 50 })
  const requests = useClientRequests(orgId, { client: clientId })
  const remove = useDeleteClient(orgId)
  const [editing, setEditing] = useState(false)
  const canManage = can('clients.manage')
  const canAnswer = can('clients.manage') || can('projects.manage')

  if (client.isError)
    return (
      <Card className="mt-6">
        <ErrorState message={errorMessage(client.error)} onRetry={() => client.refetch()} />
      </Card>
    )
  if (client.isLoading || !client.data) return <div className="space-y-4"><Skeleton className="h-8 w-64" /><Skeleton className="h-64 w-full" /></div>
  const c = client.data

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <Link to="/app/clients" className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" /> Clients
      </Link>
      <PageHeader
        title={c.name}
        description={<span className="inline-flex items-center gap-2">{c.company || 'No company'} <Badge variant={STATUS_VARIANT[c.status]}>{STATUS_LABEL[c.status]}</Badge></span>}
        actions={
          canManage && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild><Button variant="outline" size="icon" aria-label="Client actions"><MoreHorizontal /></Button></DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setEditing(true)}><Pencil /> Edit client</DropdownMenuItem>
                <ConfirmDialog
                  trigger={<DropdownMenuItem onSelect={(e) => e.preventDefault()} className="text-destructive focus:text-destructive"><Trash2 /> Delete client</DropdownMenuItem>}
                  title={`Delete ${c.name}?`}
                  description="Their projects stay, without a client. Portal users lose access to this client's projects."
                  confirmLabel="Delete client"
                  onConfirm={async () => {
                    try {
                      await remove.mutateAsync(c.id)
                      toast.success('Client deleted')
                      navigate('/app/clients')
                    } catch (e) {
                      toast.error(errorMessage(e))
                      throw e
                    }
                  }}
                />
              </DropdownMenuContent>
            </DropdownMenu>
          )
        }
      />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader><CardTitle>Contact</CardTitle></CardHeader>
          <CardContent className="space-y-2.5 text-sm">
            <ContactRow icon={Mail} value={c.email} href={c.email ? `mailto:${c.email}` : undefined} />
            <ContactRow icon={Phone} value={c.phone} />
            <ContactRow icon={Globe} value={c.website} href={/^https?:\/\//.test(c.website) ? c.website : undefined} />
            <ContactRow icon={Building2} value={[c.industry, c.country].filter(Boolean).join(' · ')} />
            {c.notes && <p className="border-t pt-3 whitespace-pre-wrap text-muted-foreground">{c.notes}</p>}
            <div className="border-t pt-3">
              <p className="mb-2 text-xs font-medium text-muted-foreground">Portal access</p>
              {c.portal_users.length === 0 ? (
                <p className="text-muted-foreground">Nobody yet.</p>
              ) : (
                <ul className="space-y-2">
                  {c.portal_users.map((u) => (
                    <li key={u.id} className="flex items-center gap-2">
                      <UserAvatar name={u.full_name} src={u.avatar_url || undefined} className="size-6" />
                      <span className="truncate">{u.full_name}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </CardContent>
        </Card>
        <div className="space-y-4 lg:col-span-2">
          <Card>
            <CardHeader><CardTitle>Requests</CardTitle></CardHeader>
            <CardContent>
              {requests.isError ? (
                <ErrorState onRetry={() => requests.refetch()} />
              ) : requests.isLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : (
                <RequestList requests={requests.data!.results} canAnswer={canAnswer} />
              )}
            </CardContent>
          </Card>
          <div>
            <h2 className="mb-3 text-sm font-semibold">Projects</h2>
            {projects.isLoading ? (
              <Skeleton className="h-40 w-full rounded-xl" />
            ) : (projects.data?.results.length ?? 0) === 0 ? (
              <Card><CardContent className="text-sm text-muted-foreground">No projects for this client yet.</CardContent></Card>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2">{projects.data!.results.map((p) => <ProjectCard key={p.id} project={p} />)}</div>
            )}
          </div>
        </div>
      </div>
      {canManage && <ClientFormDialog orgId={orgId} client={c} open={editing} onOpenChange={setEditing} />}
    </motion.div>
  )
}

function ContactRow({ icon: Icon, value, href }: { icon: typeof Mail; value: string; href?: string }) {
  return (
    <p className="flex items-center gap-2">
      <Icon className="size-4 shrink-0 text-muted-foreground" />
      {!value ? (
        <span className="text-muted-foreground">Not set</span>
      ) : href ? (
        <a href={href} className="truncate text-primary hover:underline" target={href.startsWith('http') ? '_blank' : undefined} rel="noreferrer noopener">{value}</a>
      ) : (
        <span className="truncate">{value}</span>
      )}
    </p>
  )
}

export function RequestList({ requests, canAnswer = false, showClient = false }: { requests: ClientRequest[]; canAnswer?: boolean; showClient?: boolean }) {
  const [answering, setAnswering] = useState<ClientRequest | null>(null)
  if (requests.length === 0)
    return <EmptyState icon={MessageSquarePlus} title="No requests" description="Change, feature and support requests show up here." className="py-6" />
  return (
    <>
      <ul className="divide-y">
        {requests.map((r) => (
          <li key={r.id} className="py-3">
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-medium">{r.title}</p>
              <Badge variant="outline">{REQUEST_KIND_LABEL[r.kind]}</Badge>
              <Badge variant={REQUEST_STATUS_VARIANT[r.status]}>{r.status === 'new' ? 'Waiting' : r.status === 'accepted' ? 'Accepted' : 'Declined'}</Badge>
              {canAnswer && r.status === 'new' && (
                <Button size="sm" variant="outline" className="ml-auto" onClick={() => setAnswering(r)}>Answer</Button>
              )}
            </div>
            {r.description && <p className="mt-1 text-sm whitespace-pre-wrap text-muted-foreground">{r.description}</p>}
            <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
              <UserRound className="size-3" />
              {r.submitted_by?.full_name ?? 'Someone'}
              {showClient && <> for {r.client_name}</>}
              {r.project_name && <> · {r.project_name}</>} · {timeAgo(r.created_at)}
            </p>
            {r.response && (
              <p className="mt-2 rounded-md bg-muted px-3 py-2 text-sm">
                <span className="font-medium">{r.responded_by?.full_name ?? 'The team'}:</span> {r.response}
              </p>
            )}
          </li>
        ))}
      </ul>
      {answering && <AnswerDialog request={answering} onClose={() => setAnswering(null)} />}
    </>
  )
}

function AnswerDialog({ request, onClose }: { request: ClientRequest; onClose: () => void }) {
  const { orgId } = useWorkspaceInfo()
  const answer = useAnswerRequest(orgId)
  const [response, setResponse] = useState('')
  const send = (status: 'accepted' | 'declined') =>
    answer.mutate(
      { id: request.id, status, response: response.trim() },
      {
        onSuccess: () => {
          toast.success(status === 'accepted' ? 'Request accepted' : 'Request declined')
          onClose()
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Answer “{request.title}”</DialogTitle>
          <DialogDescription>The client sees your answer in their portal.</DialogDescription>
        </DialogHeader>
        <Textarea value={response} onChange={(e) => setResponse(e.target.value)} rows={4} placeholder="Add a note for the client (optional)" aria-label="Answer" />
        <DialogFooter>
          <Button variant="outline" disabled={answer.isPending} onClick={() => send('declined')}>Decline</Button>
          <Button loading={answer.isPending} onClick={() => send('accepted')}>Accept</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
