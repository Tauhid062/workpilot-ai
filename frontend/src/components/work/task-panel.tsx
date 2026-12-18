import { Lock, MessageSquare, MoreHorizontal, Pencil, Plus, Send, Trash2, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { ErrorState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import {
  useCommentActions,
  useComments,
  useDeleteTask,
  useMilestones,
  useProjectMembers,
  useSaveTask,
  useSubtaskActions,
  useSubtasks,
  useTask,
  useTaskActivity,
} from '@/features/projects/api'
import { describeActivity, PRIORITIES, TASK_STATUSES } from '@/features/projects/meta'
import { errorMessage } from '@/lib/errors'
import { cn, timeAgo } from '@/lib/utils'
import { useAuthStore } from '@/store/auth'
import type { Task, TaskInput } from '@/types/work'
import { Progress, ProjectDot } from './bits'

const NONE = '__none__'

/** Open and close the task panel through the `?task=` URL parameter, so a
 * task can be linked to and the back button closes it. */
export function useTaskPanel() {
  const [params, setParams] = useSearchParams()
  const open = (id: string) => {
    const next = new URLSearchParams(params)
    next.set('task', id)
    setParams(next)
  }
  const close = () => {
    const next = new URLSearchParams(params)
    next.delete('task')
    setParams(next, { replace: true })
  }
  return { taskId: params.get('task'), open, close }
}

export function TaskPanelHost({ orgId, permissions, isClient }: { orgId: string; permissions: string[]; isClient: boolean }) {
  const { taskId, close } = useTaskPanel()
  return (
    <Sheet open={!!taskId} onOpenChange={(o) => !o && close()}>
      <SheetContent side="right" className="w-[38rem] max-w-[100vw] bg-background" aria-describedby={undefined}>
        {taskId && (
          <TaskPanel key={taskId} orgId={orgId} taskId={taskId} onClose={close} permissions={permissions} isClient={isClient} />
        )}
      </SheetContent>
    </Sheet>
  )
}

function TaskPanel({ orgId, taskId, onClose, permissions, isClient }: {
  orgId: string
  taskId: string
  onClose: () => void
  permissions: string[]
  isClient: boolean
}) {
  const task = useTask(orgId, taskId)
  if (task.isLoading)
    return (
      <div className="space-y-4 p-6">
        <SheetTitle className="sr-only">Loading task</SheetTitle>
        <Skeleton className="h-5 w-24" />
        <Skeleton className="h-8 w-3/4" />
        <Skeleton className="h-32 w-full" />
      </div>
    )
  if (task.isError || !task.data)
    return (
      <div className="p-6">
        <SheetTitle className="sr-only">Task</SheetTitle>
        <ErrorState message={errorMessage(task.error)} onRetry={() => task.refetch()} />
      </div>
    )
  return <TaskBody orgId={orgId} task={task.data} onClose={onClose} permissions={permissions} isClient={isClient} />
}

function TaskBody({ orgId, task, onClose, permissions, isClient }: {
  orgId: string
  task: Task
  onClose: () => void
  permissions: string[]
  isClient: boolean
}) {
  const save = useSaveTask(orgId)
  const del = useDeleteTask(orgId)
  const members = useProjectMembers(orgId, task.project.id)
  const milestones = useMilestones(orgId, { project: task.project.id })
  const editable = (field: string) => task.editable_fields.includes('*') || task.editable_fields.includes(field)
  const canWork = task.editable_fields.length > 0
  const [title, setTitle] = useState(task.title)
  const [description, setDescription] = useState(task.description)
  useEffect(() => setTitle(task.title), [task.title])
  useEffect(() => setDescription(task.description), [task.description])

  const update = (body: TaskInput, message?: string) =>
    save.mutate(
      { id: task.id, body },
      { onSuccess: () => message && toast.success(message), onError: (e) => toast.error(errorMessage(e)) },
    )

  const field = (label: string, control: ReactNode) => (
    <div className="grid grid-cols-[7rem_1fr] items-center gap-2">
      <span className="text-[13px] text-muted-foreground">{label}</span>
      <div className="min-w-0">{control}</div>
    </div>
  )

  const selectFor = (name: keyof TaskInput, value: string, items: { value: string; label: string }[], allowed: boolean) => (
    <Select
      value={value}
      disabled={!allowed || save.isPending}
      onValueChange={(v) => update({ [name]: v === NONE ? null : v } as TaskInput)}
    >
      <SelectTrigger className="h-8 border-transparent bg-transparent shadow-none hover:bg-accent disabled:opacity-100" aria-label={name}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {items.map((i) => (
          <SelectItem key={i.value} value={i.value}>
            {i.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b px-5 py-3">
        <ProjectDot color={task.project.color} />
        <Link to={`/app/projects/${task.project.id}`} className="truncate text-[13px] text-muted-foreground hover:text-foreground">
          {task.project.name}
        </Link>
        <span className="text-[13px] font-medium text-muted-foreground">/ {task.code}</span>
        <div className="ml-auto flex items-center gap-1">
          {permissions.includes('tasks.manage') && (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="Task actions">
                  <MoreHorizontal />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <ConfirmDialog
                  trigger={
                    <DropdownMenuItem variant="destructive" onSelect={(e) => e.preventDefault()}>
                      <Trash2 /> Delete task
                    </DropdownMenuItem>
                  }
                  title={`Delete ${task.code}?`}
                  description="The task, its subtasks and comments are removed from the board. This is recorded in the project history."
                  confirmLabel="Delete task"
                  onConfirm={() =>
                    del.mutateAsync(task.id).then(
                      () => {
                        toast.success(`Deleted ${task.code}.`)
                        onClose()
                      },
                      (e) => {
                        toast.error(errorMessage(e))
                        throw e
                      },
                    )
                  }
                />
              </DropdownMenuContent>
            </DropdownMenu>
          )}
          <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
            <X />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-4">
        {editable('title') ? (
          <Input
            aria-label="Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={() => title.trim() && title !== task.title && update({ title: title.trim() })}
            onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
            className="h-auto border-transparent px-1 text-lg font-semibold shadow-none hover:border-input"
          />
        ) : null}
        <SheetTitle className={cn('text-lg font-semibold', editable('title') && 'sr-only')}>{task.title}</SheetTitle>

        <div className="mt-4 grid gap-1.5">
          {field('Status', selectFor('status', task.status, TASK_STATUSES.map((s) => ({ value: s.value, label: s.label })), editable('status')))}
          {field('Priority', selectFor('priority', task.priority, PRIORITIES.map((p) => ({ value: p.value, label: p.label })), editable('priority')))}
          {!isClient &&
            field(
              'Assignee',
              selectFor(
                'assignee',
                task.assignee?.id ?? NONE,
                [
                  { value: NONE, label: 'Unassigned' },
                  ...(members.data ?? []).map((m) => ({ value: m.user.id, label: m.user.full_name })),
                  ...(task.assignee && !members.data?.some((m) => m.user.id === task.assignee!.id)
                    ? [{ value: task.assignee.id, label: task.assignee.full_name }]
                    : []),
                ],
                editable('assignee'),
              ),
            )}
          {isClient && task.assignee && field('Assignee', <span className="px-3 text-sm">{task.assignee.full_name}</span>)}
          {field(
            'Milestone',
            selectFor(
              'milestone',
              task.milestone ?? NONE,
              [{ value: NONE, label: 'None' }, ...(milestones.data?.results ?? []).map((m) => ({ value: m.id, label: m.title }))],
              editable('milestone'),
            ),
          )}
          {field(
            'Start',
            <DateInput value={task.start_date} disabled={!editable('start_date')} onChange={(v) => update({ start_date: v })} label="Start date" />,
          )}
          {field(
            'Due',
            <DateInput
              value={task.due_date}
              disabled={!editable('due_date')}
              onChange={(v) => update({ due_date: v })}
              label="Due date"
              danger={task.is_overdue}
            />,
          )}
          {!isClient &&
            field(
              'Estimate',
              <EstimateInput value={task.estimate_hours} disabled={!editable('estimate_hours')} onSave={(v) => update({ estimate_hours: v })} />,
            )}
        </div>

        <div className="mt-6">
          <Label htmlFor="task-desc" className="mb-1.5 block">
            Description
          </Label>
          {editable('description') ? (
            <>
              <Textarea id="task-desc" rows={5} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Add details, links or acceptance criteria" />
              {description !== task.description && (
                <div className="mt-2 flex justify-end gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setDescription(task.description)}>
                    Cancel
                  </Button>
                  <Button size="sm" loading={save.isPending} onClick={() => update({ description }, 'Description saved.')}>
                    Save
                  </Button>
                </div>
              )}
            </>
          ) : (
            <p id="task-desc" className="text-sm whitespace-pre-wrap text-muted-foreground">
              {task.description || 'No description.'}
            </p>
          )}
        </div>

        <Subtasks orgId={orgId} task={task} canWork={canWork} />

        <Tabs defaultValue="comments" className="mt-6">
          <TabsList>
            <TabsTrigger value="comments">
              <MessageSquare className="size-3.5" /> Comments {task.comment_count > 0 && <span>({task.comment_count})</span>}
            </TabsTrigger>
            <TabsTrigger value="history">History</TabsTrigger>
          </TabsList>
          <TabsContent value="comments" className="mt-3">
            <Comments orgId={orgId} taskId={task.id} isClient={isClient} canComment={isClient ? permissions.includes('feedback.submit') : true} />
          </TabsContent>
          <TabsContent value="history" className="mt-3">
            <History orgId={orgId} taskId={task.id} />
          </TabsContent>
        </Tabs>
      </div>
    </div>
  )
}

function DateInput({ value, onChange, disabled, label, danger }: {
  value: string | null
  onChange: (v: string | null) => void
  disabled: boolean
  label: string
  danger?: boolean
}) {
  return (
    <Input
      type="date"
      aria-label={label}
      value={value ?? ''}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value || null)}
      className={cn('h-8 w-44 border-transparent bg-transparent shadow-none hover:border-input disabled:opacity-100', danger && 'text-destructive')}
    />
  )
}

function EstimateInput({ value, onSave, disabled }: { value: string | null; onSave: (v: string | null) => void; disabled: boolean }) {
  const [draft, setDraft] = useState(value ?? '')
  useEffect(() => setDraft(value ?? ''), [value])
  return (
    <div className="flex items-center gap-1">
      <Input
        aria-label="Estimate in hours"
        inputMode="decimal"
        value={draft}
        disabled={disabled}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={() => {
          const clean = draft.trim()
          if (clean === (value ?? '')) return
          if (clean && !/^\d{1,4}(\.\d)?$/.test(clean)) {
            toast.error('Use hours like 4 or 2.5.')
            setDraft(value ?? '')
            return
          }
          onSave(clean || null)
        }}
        className="h-8 w-20 border-transparent bg-transparent shadow-none hover:border-input disabled:opacity-100"
        placeholder="—"
      />
      <span className="text-xs text-muted-foreground">hours</span>
    </div>
  )
}

function Subtasks({ orgId, task, canWork }: { orgId: string; task: Task; canWork: boolean }) {
  const subs = useSubtasks(orgId, task.id)
  const actions = useSubtaskActions(orgId, task.id)
  const [draft, setDraft] = useState('')
  const items = subs.data ?? []
  const done = items.filter((s) => s.is_done).length
  const onError = (e: unknown) => toast.error(errorMessage(e))

  return (
    <div className="mt-6">
      <div className="mb-2 flex items-center justify-between">
        <span className="text-sm font-medium">Subtasks</span>
        {items.length > 0 && (
          <span className="text-xs text-muted-foreground">
            {done} of {items.length}
          </span>
        )}
      </div>
      {items.length > 0 && <Progress value={Math.round((done / items.length) * 100)} className="mb-2" />}
      {subs.isLoading ? (
        <Skeleton className="h-8 w-full" />
      ) : (
        <ul className="space-y-0.5">
          {items.map((s) => (
            <li key={s.id} className="group flex items-center gap-2.5 rounded-md px-1.5 py-1.5 hover:bg-accent">
              <Checkbox
                id={`sub-${s.id}`}
                checked={s.is_done}
                disabled={!canWork}
                onCheckedChange={(c) => actions.update.mutate({ id: s.id, is_done: c === true }, { onError })}
              />
              <label htmlFor={`sub-${s.id}`} className={cn('flex-1 text-sm', s.is_done && 'text-muted-foreground line-through')}>
                {s.title}
              </label>
              {canWork && (
                <button
                  type="button"
                  aria-label={`Remove ${s.title}`}
                  className="cursor-pointer text-muted-foreground opacity-0 group-hover:opacity-100 focus:opacity-100"
                  onClick={() => actions.remove.mutate(s.id, { onError })}
                >
                  <X className="size-3.5" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canWork && (
        <form
          className="mt-1.5 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            const title = draft.trim()
            if (!title) return
            actions.add.mutate(title, { onSuccess: () => setDraft(''), onError })
          }}
        >
          <Input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Add a subtask" aria-label="New subtask" className="h-8" />
          <Button type="submit" size="sm" variant="outline" loading={actions.add.isPending} disabled={!draft.trim()}>
            <Plus /> Add
          </Button>
        </form>
      )}
    </div>
  )
}

function Comments({ orgId, taskId, isClient, canComment }: { orgId: string; taskId: string; isClient: boolean; canComment: boolean }) {
  const me = useAuthStore((s) => s.user)!
  const comments = useComments(orgId, taskId)
  const actions = useCommentActions(orgId, taskId)
  const [body, setBody] = useState('')
  const [internal, setInternal] = useState(false)
  const [editing, setEditing] = useState<{ id: string; body: string } | null>(null)
  const onError = (e: unknown) => toast.error(errorMessage(e))

  if (comments.isError) return <ErrorState message={errorMessage(comments.error)} onRetry={() => comments.refetch()} />
  return (
    <div>
      {comments.isLoading ? (
        <Skeleton className="h-16 w-full" />
      ) : comments.data!.length === 0 ? (
        <p className="py-3 text-sm text-muted-foreground">No comments yet.</p>
      ) : (
        <ul className="space-y-4">
          {comments.data!.map((c) => (
            <li key={c.id} className="flex gap-3">
              <UserAvatar name={c.author?.full_name ?? 'Former member'} src={c.author?.avatar_url || undefined} className="size-7" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2 text-[13px]">
                  <span className="font-medium">{c.author?.full_name ?? 'Former member'}</span>
                  <span className="text-muted-foreground">{timeAgo(c.created_at)}</span>
                  {c.edited_at && <span className="text-xs text-muted-foreground">(edited)</span>}
                  {c.is_internal && (
                    <Badge variant="warning">
                      <Lock /> Internal
                    </Badge>
                  )}
                  {c.author?.id === me.id && editing?.id !== c.id && (
                    <span className="ml-auto flex gap-1">
                      <button type="button" className="cursor-pointer text-muted-foreground hover:text-foreground" aria-label="Edit comment" onClick={() => setEditing({ id: c.id, body: c.body })}>
                        <Pencil className="size-3.5" />
                      </button>
                      <button
                        type="button"
                        className="cursor-pointer text-muted-foreground hover:text-destructive"
                        aria-label="Delete comment"
                        onClick={() => actions.remove.mutate(c.id, { onError })}
                      >
                        <Trash2 className="size-3.5" />
                      </button>
                    </span>
                  )}
                </div>
                {editing?.id === c.id ? (
                  <div className="mt-1.5">
                    <Textarea rows={2} value={editing.body} onChange={(e) => setEditing({ id: c.id, body: e.target.value })} aria-label="Edit comment" />
                    <div className="mt-1.5 flex justify-end gap-2">
                      <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                        Cancel
                      </Button>
                      <Button
                        size="sm"
                        loading={actions.edit.isPending}
                        disabled={!editing.body.trim()}
                        onClick={() => actions.edit.mutate({ id: c.id, body: editing.body }, { onSuccess: () => setEditing(null), onError })}
                      >
                        Save
                      </Button>
                    </div>
                  </div>
                ) : (
                  <p className="mt-0.5 text-sm whitespace-pre-wrap">{c.body}</p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {canComment && (
        <form
          className="mt-4 rounded-lg border bg-card p-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (!body.trim()) return
            actions.add.mutate(
              { body, is_internal: !isClient && internal },
              { onSuccess: () => setBody(''), onError },
            )
          }}
        >
          <Textarea
            rows={2}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder={isClient ? 'Write a comment for the team' : 'Write a comment'}
            aria-label="New comment"
            className="min-h-14 border-0 shadow-none focus-visible:ring-0"
          />
          <div className="flex items-center justify-between gap-2 px-1 pt-1">
            {!isClient ? (
              <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-muted-foreground">
                <Checkbox checked={internal} onCheckedChange={(c) => setInternal(c === true)} />
                Internal (hidden from clients)
              </label>
            ) : (
              <span className="text-xs text-muted-foreground">The project team sees this.</span>
            )}
            <Button type="submit" size="sm" loading={actions.add.isPending} disabled={!body.trim()}>
              <Send /> Comment
            </Button>
          </div>
        </form>
      )}
    </div>
  )
}

function History({ orgId, taskId }: { orgId: string; taskId: string }) {
  const history = useTaskActivity(orgId, taskId)
  if (history.isLoading) return <Skeleton className="h-16 w-full" />
  if (history.isError) return <ErrorState message={errorMessage(history.error)} onRetry={() => history.refetch()} />
  return (
    <ol className="relative space-y-3 border-l pl-4">
      {history.data!.map((a) => (
        <li key={a.id} className="text-[13px]">
          <span className="absolute -left-[4.5px] mt-1.5 size-2 rounded-full bg-border" />
          <span className="font-medium">{a.actor?.full_name ?? 'Someone'}</span> <span className="text-muted-foreground">{describeActivity(a)}</span>
          <div className="text-xs text-muted-foreground">{timeAgo(a.created_at)}</div>
        </li>
      ))}
    </ol>
  )
}
