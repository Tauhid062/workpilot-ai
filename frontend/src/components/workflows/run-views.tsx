import { CircleAlert, CircleCheck, FlaskConical, Info, RotateCcw, TriangleAlert, XCircle } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useRun, useRunAction, useWorkflowRuns } from '@/features/workflows/api'
import { APPROVAL_STATUS, OPEN_RUN, RUN_STATUS } from '@/features/workflows/labels'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn, formatDate, timeAgo } from '@/lib/utils'
import type { ExecutionDetail, ExecutionLog, NodeDef } from '@/types/workflows'

export function RunStatusBadge({ status }: { status: keyof typeof RUN_STATUS }) {
  const s = RUN_STATUS[status]
  return <Badge variant={s.tone}>{s.label}</Badge>
}

export function RunsPanel({ workflowId, errorsOnly }: { workflowId: string; errorsOnly: boolean }) {
  const { orgId } = useWorkspaceInfo()
  const runs = useWorkflowRuns(orgId, workflowId, errorsOnly)
  const [open, setOpen] = useState<string | null>(null)

  if (runs.isLoading) return <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
  if (runs.isError) return <ErrorState message={errorMessage(runs.error)} onRetry={() => runs.refetch()} />
  if (runs.data!.length === 0) {
    return (
      <EmptyState
        icon={errorsOnly ? CircleCheck : FlaskConical}
        title={errorsOnly ? 'No failed runs' : 'No runs yet'}
        description={errorsOnly ? 'Runs that fail after all their retries show up here.' : 'Runs appear here when the trigger fires, or when you test the workflow.'}
      />
    )
  }
  return (
    <>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Started</TableHead>
            <TableHead>Event</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Attempts</TableHead>
            <TableHead>{errorsOnly ? 'Error' : 'Version'}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {runs.data!.map((r) => (
            <TableRow key={r.id}>
              <TableCell>
                <button type="button" className="cursor-pointer text-left font-medium hover:underline" onClick={() => setOpen(r.id)}>
                  {timeAgo(r.created_at)}
                </button>
              </TableCell>
              <TableCell className="text-sm">
                {r.event_label}
                {r.is_test && <Badge variant="outline" className="ml-2">Test</Badge>}
              </TableCell>
              <TableCell><RunStatusBadge status={r.status} /></TableCell>
              <TableCell className="tabular-nums">{r.attempts} of {r.max_attempts}</TableCell>
              <TableCell className="max-w-72 truncate text-sm text-muted-foreground">{errorsOnly ? r.error_message : `v${r.version}`}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <RunDialog runId={open} onClose={() => setOpen(null)} />
    </>
  )
}

export function RunDialog({ runId, onClose }: { runId: string | null; onClose: () => void }) {
  const { orgId, can } = useWorkspaceInfo()
  const run = useRun(orgId, runId)
  const retry = useRunAction(orgId, 'retry')
  const cancel = useRunAction(orgId, 'cancel')
  const r = run.data

  const act = (fn: typeof retry, done: string) =>
    fn.mutateAsync(r!.id).then(() => { toast.success(done); run.refetch() }, (e) => toast.error(errorMessage(e)))

  return (
    <Dialog open={!!runId} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-h-[85vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Run details</DialogTitle>
          <DialogDescription>{r ? `${r.event_label} · ${formatDate(r.created_at, { dateStyle: 'medium', timeStyle: 'short' })}` : 'Loading…'}</DialogDescription>
        </DialogHeader>
        {run.isLoading ? (
          <Skeleton className="h-40" />
        ) : run.isError ? (
          <ErrorState message={errorMessage(run.error)} onRetry={() => run.refetch()} />
        ) : r ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <RunStatusBadge status={r.status} />
              {r.is_test && <Badge variant="outline">Test run, nothing changed</Badge>}
              <span className="text-xs text-muted-foreground">Attempt {r.attempts} of {r.max_attempts} · version {r.version}</span>
              <div className="ml-auto flex gap-2">
                {can('workflows.manage') && r.status === 'failed' && !r.is_test && (
                  <Button size="sm" variant="outline" loading={retry.isPending} onClick={() => act(retry, 'Run queued again')}><RotateCcw /> Retry</Button>
                )}
                {can('workflows.manage') && OPEN_RUN.includes(r.status) && !r.is_test && (
                  <Button size="sm" variant="outline" loading={cancel.isPending} onClick={() => act(cancel, 'Run cancelled')}><XCircle /> Cancel run</Button>
                )}
              </div>
            </div>
            {r.next_retry_at && r.status === 'retrying' && (
              <p className="text-[13px] text-muted-foreground">Next try {formatDate(r.next_retry_at, { timeStyle: 'short' })}.</p>
            )}
            <RunResult run={r} />
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  )
}

const LEVEL_ICON = { info: Info, warning: TriangleAlert, error: CircleAlert }

/** What the run did, step by step, from its logs. Shared by the run dialog and the test result. */
export function RunResult({ run, defs }: { run: ExecutionDetail; defs?: Map<string, NodeDef> }) {
  const types = new Map(run.graph.nodes.map((n) => [n.id, n.type]))
  return (
    <div className="space-y-4">
      {run.error_message && (
        <p className="flex gap-2 rounded-md bg-destructive-soft p-2.5 text-[13px] text-destructive">
          <CircleAlert className="mt-0.5 size-4 shrink-0" /> {run.error_message}
        </p>
      )}
      {run.approvals.length > 0 && (
        <div className="space-y-1.5">
          <h4 className="text-sm font-medium">Approvals</h4>
          {run.approvals.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-2 rounded-md border p-2 text-[13px]">
              <Badge variant={APPROVAL_STATUS[a.status].tone}>{APPROVAL_STATUS[a.status].label}</Badge>
              <span className="font-medium">{a.title}</span>
              {a.decided_by && <span className="text-muted-foreground">by {a.decided_by.full_name}</span>}
              {a.note && <span className="w-full text-muted-foreground">“{a.note}”</span>}
            </div>
          ))}
        </div>
      )}
      <div>
        <h4 className="mb-2 text-sm font-medium">Log</h4>
        <ol className="relative space-y-3 border-l pl-4">
          {run.logs.map((l: ExecutionLog) => {
            const Icon = LEVEL_ICON[l.level] ?? Info
            const type = l.node_type || types.get(l.node_id) || ''
            return (
              <li key={l.id} className="relative">
                <span className={cn('absolute top-0.5 -left-[25px] grid size-4 place-items-center rounded-full bg-card',
                  l.level === 'error' ? 'text-destructive' : l.level === 'warning' ? 'text-warning' : 'text-muted-foreground')}>
                  <Icon className="size-3.5" />
                </span>
                <p className="text-[13px]">{l.message}</p>
                <p className="text-xs text-muted-foreground">
                  {(defs?.get(type)?.label ?? type) || 'Run'}
                  {l.attempt > 1 && ` · attempt ${l.attempt}`} · {formatDate(l.created_at, { timeStyle: 'medium' })}
                </p>
              </li>
            )
          })}
          {run.logs.length === 0 && <li className="text-[13px] text-muted-foreground">Nothing logged yet.</li>}
        </ol>
      </div>
    </div>
  )
}
