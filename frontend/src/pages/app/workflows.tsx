import { CircleAlert, Copy, Hand, Plus, Trash2, Workflow as WorkflowIcon } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { PageHeader } from '@/components/app/page-header'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import {
  useApprovals,
  useCreateWorkflow,
  useDeleteWorkflow,
  useFromTemplate,
  useTemplates,
  useWorkflowAction,
  useWorkflows,
} from '@/features/workflows/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'

export function WorkflowsPage() {
  const { orgId, can, isClient } = useWorkspaceInfo()
  const navigate = useNavigate()
  const workflows = useWorkflows(orgId)
  const pending = useApprovals(orgId, 'pending', !isClient)
  const duplicate = useWorkflowAction(orgId, 'duplicate')
  const remove = useDeleteWorkflow(orgId)
  const manage = can('workflows.manage')
  const [creating, setCreating] = useState(false)
  const waiting = pending.data?.filter((a) => a.can_decide).length ?? 0

  return (
    <div>
      <PageHeader
        title="Workflows"
        description="Automate routine work: a trigger starts the run, conditions decide the path and actions do the work. Sensitive steps wait for a person to approve."
        actions={
          <>
            <Button variant="outline" asChild>
              <Link to="/app/workflows/approvals">
                <Hand /> Approvals{waiting > 0 && <Badge variant="warning" className="ml-1">{waiting}</Badge>}
              </Link>
            </Button>
            {manage && <Button onClick={() => setCreating(true)}><Plus /> New workflow</Button>}
          </>
        }
      />

      {manage && <TemplateGallery />}

      <Card>
        <CardHeader><CardTitle>Your workflows</CardTitle></CardHeader>
        <CardContent className="pt-0">
          {workflows.isLoading ? (
            <div className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-11" />)}</div>
          ) : workflows.isError ? (
            <ErrorState message={errorMessage(workflows.error)} onRetry={() => workflows.refetch()} />
          ) : workflows.data!.length === 0 ? (
            <EmptyState
              icon={WorkflowIcon}
              title="No workflows yet"
              description={manage ? 'Start from a template above, or build one from scratch.' : 'Nobody has set up a workflow in this workspace yet.'}
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Trigger</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Runs (7 days)</TableHead>
                  <TableHead>Last run</TableHead>
                  {manage && <TableHead className="w-24"><span className="sr-only">Actions</span></TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {workflows.data!.map((wf) => (
                  <TableRow key={wf.id}>
                    <TableCell>
                      <Link to={`/app/workflows/${wf.id}`} className="font-medium hover:underline">{wf.name}</Link>
                      {wf.description && <p className="line-clamp-1 text-xs text-muted-foreground">{wf.description}</p>}
                    </TableCell>
                    <TableCell className="text-sm">{wf.trigger_label || 'No trigger yet'}</TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        <Badge variant={wf.is_active ? 'success' : 'neutral'}>{wf.is_active ? 'On' : 'Off'}</Badge>
                        {wf.waiting > 0 && <Badge variant="warning">{wf.waiting} waiting</Badge>}
                      </div>
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {wf.runs_7d}
                      {wf.failed_7d > 0 && (
                        <span className="ml-2 inline-flex items-center gap-0.5 text-destructive"><CircleAlert className="size-3.5" />{wf.failed_7d} failed</span>
                      )}
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">{wf.last_run_at ? timeAgo(wf.last_run_at) : 'Never'}</TableCell>
                    {manage && (
                      <TableCell>
                        <div className="flex justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label={`Duplicate ${wf.name}`}
                            onClick={() => duplicate.mutateAsync(wf.id).then((copy) => navigate(`/app/workflows/${copy.id}`), (e) => toast.error(errorMessage(e)))}
                          >
                            <Copy />
                          </Button>
                          <ConfirmDialog
                            trigger={<Button variant="ghost" size="icon-sm" aria-label={`Delete ${wf.name}`}><Trash2 /></Button>}
                            title={`Delete “${wf.name}”?`}
                            description="It stops running straight away. Its past runs are kept."
                            confirmLabel="Delete"
                            onConfirm={() => remove.mutateAsync(wf.id).then(() => toast.success('Workflow deleted'))}
                          />
                        </div>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <NewWorkflowDialog open={creating} onOpenChange={setCreating} />
    </div>
  )
}

function TemplateGallery() {
  const { orgId } = useWorkspaceInfo()
  const navigate = useNavigate()
  const templates = useTemplates(orgId)
  const use = useFromTemplate(orgId)
  if (!templates.data?.length) return null
  return (
    <section className="mb-6">
      <h2 className="mb-3 text-sm font-medium text-muted-foreground">Start from a template</h2>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {templates.data.map((t) => (
          <Card key={t.key} className="flex flex-col">
            <CardHeader className="pb-2">
              <CardTitle className="text-[15px]">{t.name}</CardTitle>
              <CardDescription>{t.description}</CardDescription>
            </CardHeader>
            <CardContent className="mt-auto flex items-center justify-between gap-2 pt-0">
              {t.needs_project ? <span className="text-xs text-muted-foreground">Pick a project after</span> : <span />}
              <Button
                size="sm"
                variant="soft"
                aria-label={`Use template ${t.name}`}
                loading={use.isPending && use.variables === t.key}
                onClick={() => use.mutateAsync(t.key).then((wf) => navigate(`/app/workflows/${wf.id}`), (e) => toast.error(errorMessage(e)))}
              >
                Use template
              </Button>
            </CardContent>
          </Card>
        ))}
      </div>
    </section>
  )
}

function NewWorkflowDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const { orgId } = useWorkspaceInfo()
  const navigate = useNavigate()
  const create = useCreateWorkflow(orgId)
  const [name, setName] = useState('')
  const [error, setError] = useState<string>()

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return setError('Give the workflow a name.')
    try {
      const wf = await create.mutateAsync({ name: name.trim(), graph: { nodes: [], edges: [] } })
      onOpenChange(false)
      setName('')
      navigate(`/app/workflows/${wf.id}`)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>New workflow</DialogTitle>
            <DialogDescription>It starts turned off. Add a trigger and steps, test it, then turn it on.</DialogDescription>
          </DialogHeader>
          <FormField id="wf-name" label="Name" error={error}>
            <Input id="wf-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} autoFocus />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={create.isPending}>Create and open</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
