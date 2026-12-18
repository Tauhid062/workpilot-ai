import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useClients } from '@/features/clients/api'
import { PROJECT_COLORS, PROJECT_STATUSES, PRIORITIES } from '@/features/projects/meta'
import { useSaveProject, useTeamOptions } from '@/features/projects/api'
import { handleFormError } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { Priority, Project, ProjectStatus } from '@/types/work'

const NONE = '__none__'

const schema = z
  .object({
    name: z.string().trim().min(2, { error: 'Use at least 2 characters.' }).max(160),
    key: z
      .string()
      .trim()
      .regex(/^([A-Za-z][A-Za-z0-9]{1,5})?$/, { error: 'Use 2–6 letters or digits, starting with a letter.' }),
    description: z.string().max(5000),
    status: z.string(),
    priority: z.string(),
    color: z.string(),
    client: z.string(),
    lead: z.string(),
    start_date: z.string(),
    due_date: z.string(),
    budget: z
      .string()
      .trim()
      .regex(/^(\d{1,10}(\.\d{1,2})?)?$/, { error: 'Enter an amount like 12000 or 12000.50.' }),
  })
  .refine((v) => !v.start_date || !v.due_date || v.due_date >= v.start_date, {
    path: ['due_date'],
    error: 'The due date is before the start date.',
  })
type Values = z.infer<typeof schema>

const FIELDS = ['name', 'key', 'description', 'status', 'priority', 'client', 'lead', 'start_date', 'due_date', 'budget']

export function ProjectFormDialog({ orgId, project, open, onOpenChange, canSeeClients, currency }: {
  orgId: string
  project?: Project
  open: boolean
  onOpenChange: (o: boolean) => void
  canSeeClients: boolean
  currency: string
}) {
  const navigate = useNavigate()
  const save = useSaveProject(orgId)
  const clients = useClients(orgId, { page_size: 100, ordering: 'name' }, open && canSeeClients)
  const team = useTeamOptions(orgId, open)
  const defaults = (): Values => ({
    name: project?.name ?? '',
    key: project?.key ?? '',
    description: project?.description ?? '',
    status: project?.status ?? 'planning',
    priority: project?.priority ?? 'medium',
    color: project?.color ?? PROJECT_COLORS[0],
    client: project?.client?.id ?? NONE,
    lead: project?.lead?.id ?? NONE,
    start_date: project?.start_date ?? '',
    due_date: project?.due_date ?? '',
    budget: project?.budget ?? '',
  })
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: defaults() })
  useEffect(() => {
    if (open) form.reset(defaults())
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, project?.id])

  const onSubmit = form.handleSubmit((v) => {
    const body = {
      name: v.name,
      description: v.description,
      status: v.status as ProjectStatus,
      priority: v.priority as Priority,
      color: v.color,
      client: v.client === NONE ? null : v.client,
      lead: v.lead === NONE ? null : v.lead,
      start_date: v.start_date || null,
      due_date: v.due_date || null,
      budget: v.budget || null,
      ...(v.key ? { key: v.key.toUpperCase() } : {}),
    }
    save.mutate(
      { id: project?.id, body },
      {
        onSuccess: (p) => {
          toast.success(project ? 'Project saved.' : `Created ${p.name}.`)
          onOpenChange(false)
          if (!project) navigate(`/app/projects/${p.id}`)
        },
        onError: (e) => handleFormError(e, form.setError, FIELDS),
      },
    )
  })

  const err = form.formState.errors
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{project ? 'Edit project' : 'New project'}</DialogTitle>
          <DialogDescription>
            {project ? 'Changes are saved to the project history.' : 'You can change any of this later.'}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="grid gap-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
            <FormField id="p-name" label="Name" error={err.name?.message}>
              <Input id="p-name" autoFocus {...form.register('name')} aria-invalid={!!err.name} />
            </FormField>
            <FormField id="p-key" label="Key" error={err.key?.message} hint={project ? undefined : 'Auto if empty'}>
              <Input id="p-key" placeholder="WEB" className="uppercase" {...form.register('key')} aria-invalid={!!err.key} />
            </FormField>
          </div>
          <FormField id="p-desc" label="Description" error={err.description?.message}>
            <Textarea id="p-desc" rows={3} {...form.register('description')} />
          </FormField>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="p-status" label="Status">
              <Controller
                control={form.control}
                name="status"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger id="p-status">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {PROJECT_STATUSES.map((s) => (
                        <SelectItem key={s.value} value={s.value}>
                          {s.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            </FormField>
            <FormField id="p-priority" label="Priority">
              <Controller
                control={form.control}
                name="priority"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger id="p-priority">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {PRIORITIES.map((p) => (
                        <SelectItem key={p.value} value={p.value}>
                          {p.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            </FormField>
            {canSeeClients && (
              <FormField id="p-client" label="Client" error={err.client?.message}>
                <Controller
                  control={form.control}
                  name="client"
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger id="p-client">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE}>Internal project</SelectItem>
                        {clients.data?.results.map((c) => (
                          <SelectItem key={c.id} value={c.id}>
                            {c.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </FormField>
            )}
            <FormField id="p-lead" label="Project lead" error={err.lead?.message}>
              <Controller
                control={form.control}
                name="lead"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger id="p-lead">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={NONE}>No lead yet</SelectItem>
                      {team.data?.map((m) => (
                        <SelectItem key={m.user.id} value={m.user.id}>
                          {m.user.full_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            </FormField>
            <FormField id="p-start" label="Start date">
              <Input id="p-start" type="date" {...form.register('start_date')} />
            </FormField>
            <FormField id="p-due" label="Due date" error={err.due_date?.message}>
              <Input id="p-due" type="date" {...form.register('due_date')} aria-invalid={!!err.due_date} />
            </FormField>
            <FormField id="p-budget" label={`Budget (${project?.currency ?? currency})`} error={err.budget?.message} hint="Hidden from clients">
              <Input id="p-budget" inputMode="decimal" placeholder="0.00" {...form.register('budget')} aria-invalid={!!err.budget} />
            </FormField>
            <FormField id="p-color" label="Colour">
              <Controller
                control={form.control}
                name="color"
                render={({ field }) => (
                  <div className="flex h-9 items-center gap-2" role="radiogroup" aria-label="Project colour">
                    {PROJECT_COLORS.map((c) => (
                      <button
                        key={c}
                        type="button"
                        role="radio"
                        aria-checked={field.value === c}
                        aria-label={c}
                        onClick={() => field.onChange(c)}
                        className={cn(
                          'size-6 cursor-pointer rounded-full ring-offset-2 ring-offset-background transition',
                          field.value === c && 'ring-2 ring-ring',
                        )}
                        style={{ background: c }}
                      />
                    ))}
                  </div>
                )}
              />
            </FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              {project ? 'Save changes' : 'Create project'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
