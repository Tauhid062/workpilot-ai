import { Pencil, Users, X } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { FormField } from '@/components/app/form-field'
import { RoleBadge } from '@/components/app/role-badge'
import { EmptyState, ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useUpdateMemberProfile, useWorkload } from '@/features/projects/api'
import { useWorkspaceInfo } from '@/features/workspace/api'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import type { RoleKey } from '@/types/api'
import type { WorkloadRow } from '@/types/work'

/** A load bar: open estimated hours as a share of weekly capacity. */
function LoadBar({ percent }: { percent: number | null }) {
  if (percent === null) return <span className="text-xs text-muted-foreground">No capacity set</span>
  const tone = percent > 100 ? 'bg-destructive' : percent > 80 ? 'bg-warning' : 'bg-success'
  const label = percent > 100 ? 'Over capacity' : percent > 80 ? 'Nearly full' : 'Has room'
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-muted" role="meter" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label={`${percent}% of capacity, ${label.toLowerCase()}`}>
        <div className={cn('h-full rounded-full', tone)} style={{ width: `${Math.min(percent, 100)}%` }} />
      </div>
      <span className="w-10 text-xs tabular-nums">{percent}%</span>
      <span className="hidden text-xs text-muted-foreground xl:inline">{label}</span>
    </div>
  )
}

export function WorkloadTable({ rows, onEdit }: { rows: WorkloadRow[]; onEdit?: (row: WorkloadRow) => void }) {
  if (rows.length === 0) return <EmptyState icon={Users} title="No teammates yet" className="py-8" />
  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Person</TableHead>
            <TableHead>Skills</TableHead>
            <TableHead className="text-right">Open</TableHead>
            <TableHead className="text-right">Overdue</TableHead>
            <TableHead className="text-right">Done (14 days)</TableHead>
            <TableHead>Load</TableHead>
            {onEdit && <TableHead className="w-10"><span className="sr-only">Edit</span></TableHead>}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.membership_id}>
              <TableCell>
                <span className="flex items-center gap-2.5">
                  <UserAvatar name={r.user.full_name} src={r.user.avatar_url || undefined} className="size-7" />
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium">{r.user.full_name}</span>
                    <span className="block truncate text-xs text-muted-foreground">{r.title || r.role_name}</span>
                  </span>
                </span>
              </TableCell>
              <TableCell>
                <span className="flex max-w-xs flex-wrap gap-1">
                  {r.skills.length ? r.skills.slice(0, 5).map((s) => <Badge key={s} variant="neutral">{s}</Badge>) : <span className="text-xs text-muted-foreground">None listed</span>}
                  {r.skills.length > 5 && <Badge variant="outline">+{r.skills.length - 5}</Badge>}
                </span>
              </TableCell>
              <TableCell className="text-right tabular-nums">
                {r.open_tasks}
                <span className="block text-xs text-muted-foreground">{r.open_hours}h of {r.weekly_capacity_hours}h</span>
              </TableCell>
              <TableCell className={cn('text-right tabular-nums', r.overdue > 0 && 'font-medium text-destructive')}>{r.overdue}</TableCell>
              <TableCell className="text-right tabular-nums">{r.done_14d}</TableCell>
              <TableCell><LoadBar percent={r.load_percent} /></TableCell>
              {onEdit && (
                <TableCell>
                  <Button variant="ghost" size="icon-sm" aria-label={`Edit skills and capacity for ${r.user.full_name}`} onClick={() => onEdit(r)}><Pencil /></Button>
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

/** The Workload tab on the Team page. */
export function WorkloadSection() {
  const { orgId, can } = useWorkspaceInfo()
  const me = useAuthStore((s) => s.user)!
  const workload = useWorkload(orgId)
  const [editing, setEditing] = useState<WorkloadRow | null>(null)
  const canManage = can('members.manage')
  const rows = workload.data ?? []
  const mine = rows.find((r) => r.user.id === me.id)

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div>
          <CardTitle>Skills and workload</CardTitle>
          <CardDescription>Open estimated hours against each person's weekly capacity. Clients are not listed.</CardDescription>
        </div>
        {!canManage && mine && <Button variant="outline" size="sm" onClick={() => setEditing(mine)}><Pencil /> Edit my skills</Button>}
      </CardHeader>
      {workload.isError ? (
        <ErrorState message={errorMessage(workload.error)} onRetry={() => workload.refetch()} />
      ) : workload.isLoading ? (
        <div className="p-4"><Skeleton className="h-40" /></div>
      ) : (
        <WorkloadTable rows={rows} onEdit={canManage ? setEditing : undefined} />
      )}
      {editing && <ProfileDialog row={editing} onClose={() => setEditing(null)} />}
    </Card>
  )
}

function ProfileDialog({ row, onClose }: { row: WorkloadRow; onClose: () => void }) {
  const { orgId } = useWorkspaceInfo()
  const update = useUpdateMemberProfile(orgId)
  const [skills, setSkills] = useState<string[]>(row.skills)
  const [draft, setDraft] = useState('')
  const [capacity, setCapacity] = useState(String(row.weekly_capacity_hours))
  const [error, setError] = useState<string>()

  const addSkill = () => {
    const v = draft.trim()
    if (!v) return
    if (!skills.some((s) => s.toLowerCase() === v.toLowerCase())) setSkills([...skills, v.slice(0, 40)])
    setDraft('')
  }
  const save = () => {
    const hours = Number(capacity)
    if (!Number.isInteger(hours) || hours < 0 || hours > 168) return setError('Capacity is whole hours between 0 and 168.')
    update.mutate(
      { membershipId: row.membership_id, skills, weekly_capacity_hours: hours },
      {
        onSuccess: () => {
          toast.success('Saved')
          onClose()
        },
        onError: (e) => setError(errorMessage(e)),
      },
    )
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{row.user.full_name}</DialogTitle>
          <DialogDescription className="flex items-center gap-2">Skills and weekly capacity <RoleBadge role={row.role as RoleKey} /></DialogDescription>
        </DialogHeader>
        <div className="grid gap-4">
          <FormField id="skill-new" label="Skills" hint="Press Enter to add a skill.">
            <div className="flex flex-wrap gap-1.5">
              {skills.map((s) => (
                <Badge key={s} variant="neutral" className="gap-1 pr-1">
                  {s}
                  <button type="button" onClick={() => setSkills(skills.filter((x) => x !== s))} aria-label={`Remove ${s}`} className="rounded hover:bg-background/60">
                    <X className="size-3" />
                  </button>
                </Badge>
              ))}
            </div>
            <Input
              id="skill-new"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ',') {
                  e.preventDefault()
                  addSkill()
                }
              }}
              onBlur={addSkill}
              placeholder="e.g. React, Figma, QA"
              maxLength={40}
            />
          </FormField>
          <FormField id="capacity" label="Weekly capacity (hours)" error={error}>
            <Input id="capacity" type="number" min={0} max={168} value={capacity} onChange={(e) => setCapacity(e.target.value)} className="w-32" />
          </FormField>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button loading={update.isPending} onClick={save}>Save</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
