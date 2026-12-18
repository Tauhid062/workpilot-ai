import { ExternalLink, GitBranch, Mail, RefreshCw, Wallet } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { NativeSelect } from '@/components/app/native-select'
import { PageHeader } from '@/components/app/page-header'
import { ErrorState } from '@/components/app/states'
import { CalendarFeedCard } from '@/components/integrations/calendar-feed-card'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import {
  type IntegrationsOverview,
  useAvailableRepos,
  useConnectGitHub,
  useDisconnectGitHub,
  useIntegrations,
  useLinkRepo,
  useRepositories,
  useSyncRepo,
  useUnlinkRepo,
  useUpdateRepo,
} from '@/features/integrations/api'
import { useProjects } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { redirectTo } from '@/lib/redirect'
import { timeAgo } from '@/lib/utils'

const GITHUB_RESULT: Record<string, [string, 'success' | 'error' | 'info']> = {
  connected: ['GitHub is connected.', 'success'],
  cancelled: ['GitHub connection was cancelled.', 'info'],
  error: ["GitHub didn't connect.", 'error'],
}

export function IntegrationsPage() {
  const { orgId } = useWorkspaceInfo()
  const overview = useIntegrations(orgId)
  const [params, setParams] = useSearchParams()

  useEffect(() => {
    const result = params.get('github')
    if (!result || !GITHUB_RESULT[result]) return
    const [text, kind] = GITHUB_RESULT[result]
    const detail = params.get('message')
    toast[kind](detail ? `${text} ${detail}` : text)
    setParams({}, { replace: true })
  }, [params, setParams])

  if (overview.isLoading) return <Skeleton className="h-96" />
  if (overview.isError || !overview.data) return <ErrorState message={errorMessage(overview.error)} onRetry={() => overview.refetch()} />
  const o = overview.data

  return (
    <div className="space-y-6">
      <PageHeader title="Integrations" description="Connect the tools your team already uses. Access tokens stay on the server." />
      <GitHubCard orgId={orgId} o={o} />
      <div className="grid gap-6 lg:grid-cols-2">
        <PaymentsCard o={o} />
        <EmailCard o={o} />
      </div>
      <CalendarFeedCard orgId={orgId} />
    </div>
  )
}

function GitHubCard({ orgId, o }: { orgId: string; o: IntegrationsOverview }) {
  const gh = o.github
  const connect = useConnectGitHub(orgId)
  const disconnect = useDisconnectGitHub(orgId)
  const start = () =>
    connect.mutateAsync().then(
      (r) => redirectTo(r.authorize_url),
      (e) => toast.error(errorMessage(e)),
    )

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <GitBranch className="size-4" /> GitHub
          {gh.connected && <Badge variant={gh.status === 'error' ? 'danger' : 'success'}>{gh.status === 'error' ? 'Needs attention' : 'Connected'}</Badge>}
        </CardTitle>
        <CardDescription>
          Show commits, pull requests and issues on projects. Mention a task code like WEB-12 in a commit or pull request to link it to the task.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {!gh.configured ? (
          <div className="rounded-md border border-dashed p-4 text-sm">
            <p className="font-medium">GitHub isn't set up on this server yet.</p>
            <p className="mt-1 text-muted-foreground">
              An admin creates a GitHub OAuth app, sets <code>GITHUB_CLIENT_ID</code> and <code>GITHUB_CLIENT_SECRET</code> in the server's
              environment, and registers this callback URL: <code className="break-all">{gh.callback_url}</code>. The README has the steps.
            </p>
          </div>
        ) : !gh.connected ? (
          <Button type="button" onClick={start} disabled={connect.isPending}>Connect GitHub</Button>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
              <p>
                Connected as <span className="font-medium">{gh.account_login}</span>
                {gh.connected_at && <span className="text-muted-foreground"> · {timeAgo(gh.connected_at)}</span>}
              </p>
              <ConfirmDialog
                trigger={<Button type="button" variant="outline" size="sm">Disconnect</Button>}
                title="Disconnect GitHub?"
                description="Linked repositories and their activity are removed from WorkPilot, and the access token is deleted. Nothing changes on GitHub except the webhooks WorkPilot added."
                confirmLabel="Disconnect"
                onConfirm={() => disconnect.mutateAsync().then(() => toast.success('GitHub disconnected'), (e) => toast.error(errorMessage(e)))}
              />
            </div>
            {gh.last_error && <p className="text-sm text-destructive">{gh.last_error}</p>}
            {!gh.webhooks_enabled && (
              <p className="text-xs text-muted-foreground">Live updates (webhooks) are off on this server, so use Sync now to pull new activity.</p>
            )}
            <Repositories orgId={orgId} />
          </>
        )}
      </CardContent>
    </Card>
  )
}

function Repositories({ orgId }: { orgId: string }) {
  const repos = useRepositories(orgId)
  const projects = useProjects(orgId, { page_size: 100 })
  const [adding, setAdding] = useState(false)
  const available = useAvailableRepos(orgId, adding)
  const link = useLinkRepo(orgId)
  const update = useUpdateRepo(orgId)
  const unlink = useUnlinkRepo(orgId)
  const sync = useSyncRepo(orgId)
  const [choice, setChoice] = useState('')
  const [project, setProject] = useState('')
  const projectOptions = projects.data?.results ?? []

  const doLink = () =>
    link.mutateAsync({ full_name: choice, project: project || null }).then(
      (r) => {
        toast.success(r.note ? `Linked. ${r.note}` : 'Linked')
        setAdding(false)
        setChoice('')
        setProject('')
      },
      (e) => toast.error(errorMessage(e)),
    )

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">Repositories</h3>
        {!adding && <Button type="button" size="sm" variant="outline" onClick={() => setAdding(true)}>Link a repository</Button>}
      </div>
      {adding && (
        <div className="grid gap-3 rounded-md border p-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <FormField id="repo-choice" label="Repository">
            <NativeSelect id="repo-choice" value={choice} onChange={(e) => setChoice(e.target.value)} disabled={available.isLoading}>
              <option value="">{available.isLoading ? 'Loading from GitHub…' : 'Choose…'}</option>
              {(available.data ?? []).filter((r) => !r.linked).map((r) => (
                <option key={r.github_id} value={r.full_name}>{r.full_name}{r.private ? ' (private)' : ''}</option>
              ))}
            </NativeSelect>
          </FormField>
          <FormField id="repo-project" label="Project">
            <NativeSelect id="repo-project" value={project} onChange={(e) => setProject(e.target.value)}>
              <option value="">No project yet</option>
              {projectOptions.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
          </FormField>
          <div className="flex gap-2">
            <Button type="button" onClick={doLink} disabled={!choice || link.isPending}>Link</Button>
            <Button type="button" variant="ghost" onClick={() => setAdding(false)}>Cancel</Button>
          </div>
          {available.isError && <p className="text-sm text-destructive sm:col-span-3">{errorMessage(available.error)}</p>}
        </div>
      )}
      {repos.isError && <ErrorState message={errorMessage(repos.error)} onRetry={() => repos.refetch()} />}
      {repos.data?.length === 0 && !adding && <p className="text-sm text-muted-foreground">No repositories linked yet.</p>}
      <ul className="divide-y rounded-md border">
        {(repos.data ?? []).map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
            <div className="min-w-48 flex-1">
              <a href={r.html_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium hover:underline">
                {r.full_name} <ExternalLink className="size-3" />
              </a>
              <p className="text-xs text-muted-foreground">
                {r.activity_count} items · {r.live_updates ? 'live updates on' : 'manual sync'}
                {r.last_synced_at ? ` · synced ${timeAgo(r.last_synced_at)}` : ''}
              </p>
            </div>
            <NativeSelect
              aria-label={`Project for ${r.full_name}`}
              className="w-48"
              value={r.project?.id ?? ''}
              onChange={(e) => update.mutate({ id: r.id, project: e.target.value || null }, { onError: (err) => toast.error(errorMessage(err)) })}
            >
              <option value="">No project</option>
              {projectOptions.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </NativeSelect>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={sync.isPending}
              onClick={() =>
                sync.mutateAsync(r.id).then(
                  (res) => toast.success(`Synced ${res.counts.commits} commits, ${res.counts.pull_requests} pull requests, ${res.counts.issues} issues`),
                  (e) => toast.error(errorMessage(e)),
                )
              }
            >
              <RefreshCw className="size-3.5" /> Sync now
            </Button>
            <ConfirmDialog
              trigger={<Button type="button" size="sm" variant="ghost">Unlink</Button>}
              title={`Unlink ${r.full_name}?`}
              description="Its activity is removed from WorkPilot. The repository on GitHub isn't touched."
              confirmLabel="Unlink"
              onConfirm={() => unlink.mutateAsync(r.id).catch((e) => toast.error(errorMessage(e)))}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}

const PAYMENT_TEXT = {
  stripe: 'Clients pay invoices by card on Stripe Checkout. Payments are recorded only when Stripe confirms them. Card details never reach WorkPilot.',
  simulated: 'Test mode. The invoice page has a clearly labelled test payment; no money moves. Set PAYMENTS_MODE=stripe with Stripe keys for real card payments.',
  off: 'Online payment is off. You can still record bank transfers and other payments by hand.',
}

function PaymentsCard({ o }: { o: IntegrationsOverview }) {
  const mode = o.payments.mode
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Wallet className="size-4" /> Payments
          <Badge variant={mode === 'stripe' ? 'success' : mode === 'simulated' ? 'warning' : 'neutral'}>
            {mode === 'stripe' ? 'Stripe' : mode === 'simulated' ? 'Test mode' : 'Off'}
          </Badge>
        </CardTitle>
        <CardDescription>{PAYMENT_TEXT[mode]}</CardDescription>
      </CardHeader>
      {mode === 'stripe' && (
        <CardContent className="text-xs text-muted-foreground">
          Stripe webhook URL: <code className="break-all">{o.payments.webhook_url}</code>
        </CardContent>
      )}
    </Card>
  )
}

function EmailCard({ o }: { o: IntegrationsOverview }) {
  const e = o.email
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Mail className="size-4" /> Email
          <Badge variant={e.delivers ? 'success' : 'warning'}>{e.delivers ? 'Sending' : 'Not sending'}</Badge>
        </CardTitle>
        <CardDescription>
          {e.delivers
            ? `Approved AI drafts and notifications go out through ${e.host || e.backend}, from ${e.from_email}.`
            : "This server writes emails to its log instead of sending them. Set EMAIL_BACKEND to the SMTP backend (Gmail, Outlook, SendGrid and others all offer SMTP) to send for real."}
        </CardDescription>
      </CardHeader>
    </Card>
  )
}
