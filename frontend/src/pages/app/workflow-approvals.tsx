import { Check, Hand, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { useApprovals, useDecideApproval } from '@/features/workflows/api'
import { APPROVAL_STATUS } from '@/features/workflows/labels'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { formatDate, timeAgo } from '@/lib/utils'
import type { Approval } from '@/types/workflows'

export function WorkflowApprovalsPage() {
  const { isClient } = useWorkspaceInfo()
  if (isClient) {
    return <EmptyState icon={Hand} title="Nothing here" description="Workflow approvals are for your team." />
  }
  return (
    <div>
      <PageHeader
        title="Approvals"
        description="Workflows stop here before sensitive steps, like creating a project or emailing a client. Nothing happens until someone decides."
        actions={<Button variant="outline" asChild><Link to="/app/workflows">All workflows</Link></Button>}
      />
      <Tabs defaultValue="pending">
        <TabsList className="mb-4">
          <TabsTrigger value="pending">Waiting</TabsTrigger>
          <TabsTrigger value="decided">Decided</TabsTrigger>
        </TabsList>
        <TabsContent value="pending"><ApprovalList status="pending" /></TabsContent>
        <TabsContent value="decided"><ApprovalList status="decided" /></TabsContent>
      </Tabs>
    </div>
  )
}

function ApprovalList({ status }: { status: 'pending' | 'decided' }) {
  const { orgId } = useWorkspaceInfo()
  const list = useApprovals(orgId, status)
  if (list.isLoading) return <div className="space-y-3">{[0, 1].map((i) => <Skeleton key={i} className="h-32" />)}</div>
  if (list.isError) return <ErrorState message={errorMessage(list.error)} onRetry={() => list.refetch()} />
  if (list.data!.length === 0) {
    return (
      <Card>
        <EmptyState
          icon={Hand}
          title={status === 'pending' ? 'Nothing is waiting' : 'No decisions yet'}
          description={status === 'pending' ? 'When a workflow needs a yes before a sensitive step, it shows up here and you get a notification.' : 'Approved, rejected and expired requests show up here.'}
        />
      </Card>
    )
  }
  return <div className="space-y-3">{list.data!.map((a) => <ApprovalCard key={a.id} approval={a} />)}</div>
}

function ApprovalCard({ approval: a }: { approval: Approval }) {
  const { orgId } = useWorkspaceInfo()
  const decide = useDecideApproval(orgId)
  const [note, setNote] = useState('')
  const s = APPROVAL_STATUS[a.status]

  const send = (approve: boolean) =>
    decide.mutateAsync({ id: a.id, approve, note: note.trim() }).then(
      () => toast.success(approve ? 'Approved. The workflow carries on.' : 'Rejected. The workflow stopped.'),
      (e) => toast.error(errorMessage(e)),
    )

  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-wrap items-start gap-2">
          <div className="min-w-0 flex-1">
            <h3 className="font-medium">{a.title}</h3>
            <p className="text-xs text-muted-foreground">
              {a.workflow.name}
              {a.project && <> · <Link to={`/app/projects/${a.project.id}`} className="hover:underline">{a.project.name}</Link></>}
              {' · '}asked {timeAgo(a.created_at)}
            </p>
          </div>
          <Badge variant={s.tone}>{s.label}</Badge>
        </div>
        {a.message && <p className="text-[13px] whitespace-pre-line">{a.message}</p>}
        {a.status === 'pending' ? (
          a.can_decide ? (
            <div className="space-y-2">
              <div className="grid gap-1.5">
                <Label htmlFor={`note-${a.id}`}>Note (optional)</Label>
                <Textarea id={`note-${a.id}`} rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" onClick={() => send(true)} loading={decide.isPending && decide.variables?.approve === true} disabled={decide.isPending}><Check /> Approve</Button>
                <Button size="sm" variant="outline" onClick={() => send(false)} loading={decide.isPending && decide.variables?.approve === false} disabled={decide.isPending}><X /> Reject</Button>
                {a.expires_at && <span className="text-xs text-muted-foreground">Expires {formatDate(a.expires_at, { dateStyle: 'medium', timeStyle: 'short' })}</span>}
              </div>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">Waiting for: {a.approver_label}.</p>
          )
        ) : (
          <p className="text-xs text-muted-foreground">
            {a.status === 'expired' ? 'Nobody decided in time, so the workflow stopped.' : `${s.label} by ${a.decided_by?.full_name ?? 'someone'}`}
            {a.decided_at && ` · ${formatDate(a.decided_at, { dateStyle: 'medium', timeStyle: 'short' })}`}
            {a.note && ` · “${a.note}”`}
          </p>
        )}
      </CardContent>
    </Card>
  )
}
