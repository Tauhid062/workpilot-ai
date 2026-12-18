import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useMilestones, useProjectMembers, useProjects, useSaveTask } from '@/features/projects/api'
import { PRIORITIES, TASK_STATUSES } from '@/features/projects/meta'
import { handleFormError } from '@/lib/errors'
import type { Priority, TaskStatus } from '@/types/work'

const NONE = '__none__'
const schema = z
  .object({
    project: z.string().min(1, { error: 'Pick a project.' }),
    title: z.string().trim().min(1, { error: 'Give the task a title.' }).max(240),
    description: z.string().max(10000),
    status: z.string(),
    priority: z.string(),
    assignee: z.string(),
    milestone: z.string(),
    start_date: z.string(),
    due_date: z.string(),
    estimate_hours: z
      .string()
      .trim()
      .regex(/^(\d{1,4}(\.\d)?)?$/, { error: 'Use hours like 4 or 2.5.' }),
  })
  .refine((v) => !v.start_date || !v.due_date || v.due_date >= v.start_date, {
    path: ['due_date'],
    error: 'The due date is before the start date.',
  })
type Values = z.infer<typeof schema>

export function TaskCreateDialog({ orgId, open, onOpenChange, projectId, status, dueDate, onCreated }: {
  orgId: string
  open: boolean
  onOpenChange: (o: boolean) => void
  projectId?: string
  status?: TaskStatus
  dueDate?: string
  onCreated?: (id: string) => void
}) {
  const save = useSaveTask(orgId)
  const projects = useProjects(orgId, { page_size: 100, ordering: 'name' })
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      project: projectId ?? '',
      title: '',
      description: '',
      status: status ?? 'todo',
      priority: 'medium',
      assignee: NONE,
      milestone: NONE,
      start_date: '',
      due_date: dueDate ?? '',
      estimate_hours: '',
    },
  })
  useEffect(() => {
    if (open)
      form.reset({
        ...form.getValues(),
        project: projectId ?? form.getValues('project'),
        title: '',
        description: '',
        status: status ?? 'todo',
        due_date: dueDate ?? '',
      })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, projectId, status, dueDate])

  const selected = form.watch('project')
  const members = useProjectMembers(orgId, selected)
  const milestones = useMilestones(orgId, { project: selected })
  const manageable = (projects.data?.results ?? []).filter((p) => p.status !== 'cancelled')

  const onSubmit = form.handleSubmit((v) =>
    save.mutate(
      {
        body: {
          project: v.project,
          title: v.title,
          description: v.description,
          status: v.status as TaskStatus,
          priority: v.priority as Priority,
          assignee: v.assignee === NONE ? null : v.assignee,
          milestone: v.milestone === NONE ? null : v.milestone,
          start_date: v.start_date || null,
          due_date: v.due_date || null,
          estimate_hours: v.estimate_hours || null,
        },
      },
      {
        onSuccess: (t) => {
          toast.success(`Created ${t.code}.`)
          onOpenChange(false)
          onCreated?.(t.id)
        },
        onError: (e) => handleFormError(e, form.setError, ['project', 'title', 'description', 'assignee', 'milestone', 'due_date', 'start_date', 'estimate_hours']),
      },
    ),
  )
  const err = form.formState.errors

  const select = (name: keyof Values, id: string, items: { value: string; label: string }[]) => (
    <Controller
      control={form.control}
      name={name}
      render={({ field }) => (
        <Select value={field.value} onValueChange={field.onChange}>
          <SelectTrigger id={id} aria-invalid={!!err[name]}>
            <SelectValue placeholder="Choose…" />
          </SelectTrigger>
          <SelectContent>
            {items.map((i) => (
              <SelectItem key={i.value} value={i.value}>
                {i.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    />
  )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>New task</DialogTitle>
          <DialogDescription>Add the details you know now. You can fill in the rest later.</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          {!projectId && (
            <FormField id="t-project" label="Project" error={err.project?.message}>
              {select('project', 't-project', manageable.map((p) => ({ value: p.id, label: `${p.key} · ${p.name}` })))}
            </FormField>
          )}
          <FormField id="t-title" label="Title" error={err.title?.message}>
            <Input id="t-title" autoFocus {...form.register('title')} aria-invalid={!!err.title} />
          </FormField>
          <FormField id="t-desc" label="Description">
            <Textarea id="t-desc" rows={3} {...form.register('description')} />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="t-status" label="Status">
              {select('status', 't-status', TASK_STATUSES.map((s) => ({ value: s.value, label: s.label })))}
            </FormField>
            <FormField id="t-priority" label="Priority">
              {select('priority', 't-priority', PRIORITIES.map((p) => ({ value: p.value, label: p.label })))}
            </FormField>
            <FormField id="t-assignee" label="Assignee" error={err.assignee?.message}>
              {select('assignee', 't-assignee', [
                { value: NONE, label: 'Unassigned' },
                ...(members.data ?? []).map((m) => ({ value: m.user.id, label: m.user.full_name })),
              ])}
            </FormField>
            <FormField id="t-milestone" label="Milestone">
              {select('milestone', 't-milestone', [
                { value: NONE, label: 'No milestone' },
                ...(milestones.data?.results ?? []).map((m) => ({ value: m.id, label: m.title })),
              ])}
            </FormField>
            <FormField id="t-start" label="Start date">
              <Input id="t-start" type="date" {...form.register('start_date')} />
            </FormField>
            <FormField id="t-due" label="Due date" error={err.due_date?.message}>
              <Input id="t-due" type="date" {...form.register('due_date')} aria-invalid={!!err.due_date} />
            </FormField>
            <FormField id="t-est" label="Estimate (hours)" error={err.estimate_hours?.message}>
              <Input id="t-est" inputMode="decimal" {...form.register('estimate_hours')} aria-invalid={!!err.estimate_hours} />
            </FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Create task
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
