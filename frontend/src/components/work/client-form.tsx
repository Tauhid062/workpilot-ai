import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { Controller, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useSaveClient } from '@/features/clients/api'
import { useMembers } from '@/features/team/api'
import { handleFormError } from '@/lib/errors'
import type { Client } from '@/types/work'

const schema = z.object({
  name: z.string().trim().min(1, { error: 'Give the client a name.' }).max(200),
  company: z.string().max(200),
  email: z.union([z.literal(''), z.email({ error: 'Enter a valid email address.' })]),
  phone: z.string().max(40),
  website: z.union([z.literal(''), z.url({ error: 'Enter a full web address, like https://example.com.' })]),
  industry: z.string().max(100),
  country: z.string().max(100),
  status: z.enum(['lead', 'active', 'inactive']),
  notes: z.string().max(5000),
  portal_user_ids: z.array(z.string()),
})
type Values = z.infer<typeof schema>
const FIELDS = ['name', 'company', 'email', 'phone', 'website', 'industry', 'country', 'status', 'notes', 'portal_user_ids']

function toValues(c?: Client): Values {
  return {
    name: c?.name ?? '',
    company: c?.company ?? '',
    email: c?.email ?? '',
    phone: c?.phone ?? '',
    website: c?.website ?? '',
    industry: c?.industry ?? '',
    country: c?.country ?? '',
    status: c?.status ?? 'active',
    notes: c?.notes ?? '',
    portal_user_ids: c?.portal_users.map((u) => u.id) ?? [],
  }
}

export function ClientFormDialog({ orgId, client, open, onOpenChange, onSaved }: {
  orgId: string
  client?: Client
  open: boolean
  onOpenChange: (o: boolean) => void
  onSaved?: (c: Client) => void
}) {
  const save = useSaveClient(orgId)
  // Only people who joined the workspace with the Client role can see a portal.
  const clientMembers = useMembers(open ? orgId : undefined, { role: 'client' })
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(client) })
  useEffect(() => {
    if (open) form.reset(toValues(client))
  }, [open, client, form])
  const { errors } = form.formState

  const submit = form.handleSubmit((v) =>
    save.mutate(
      { id: client?.id, body: v },
      {
        onSuccess: (c) => {
          toast.success(client ? 'Client saved' : 'Client added')
          onOpenChange(false)
          onSaved?.(c)
        },
        onError: (e) => handleFormError(e, form.setError, FIELDS),
      },
    ),
  )
  const members = (clientMembers.data?.results ?? []).filter((m) => m.status === 'active')

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{client ? 'Edit client' : 'Add client'}</DialogTitle>
          <DialogDescription>Contact details stay inside your workspace. Portal access is optional.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="grid gap-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="c-name" label="Name" error={errors.name?.message}>
              <Input id="c-name" autoFocus {...form.register('name')} aria-invalid={!!errors.name} />
            </FormField>
            <FormField id="c-company" label="Company" error={errors.company?.message}>
              <Input id="c-company" {...form.register('company')} />
            </FormField>
            <FormField id="c-email" label="Email" error={errors.email?.message}>
              <Input id="c-email" type="email" {...form.register('email')} aria-invalid={!!errors.email} />
            </FormField>
            <FormField id="c-phone" label="Phone" error={errors.phone?.message}>
              <Input id="c-phone" {...form.register('phone')} />
            </FormField>
            <FormField id="c-website" label="Website" error={errors.website?.message}>
              <Input id="c-website" placeholder="https://" {...form.register('website')} aria-invalid={!!errors.website} />
            </FormField>
            <FormField id="c-industry" label="Industry" error={errors.industry?.message}>
              <Input id="c-industry" {...form.register('industry')} />
            </FormField>
            <FormField id="c-country" label="Country" error={errors.country?.message}>
              <Input id="c-country" {...form.register('country')} />
            </FormField>
            <FormField id="c-status" label="Status">
              <Controller
                control={form.control}
                name="status"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger id="c-status"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="lead">Lead</SelectItem>
                      <SelectItem value="active">Active</SelectItem>
                      <SelectItem value="inactive">Inactive</SelectItem>
                    </SelectContent>
                  </Select>
                )}
              />
            </FormField>
          </div>
          <FormField id="c-notes" label="Notes" error={errors.notes?.message}>
            <Textarea id="c-notes" rows={3} {...form.register('notes')} />
          </FormField>
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-medium">Portal access</legend>
            {errors.portal_user_ids?.message && <p role="alert" className="text-xs text-destructive">{errors.portal_user_ids.message}</p>}
            {members.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                Invite someone with the Client role from the Team page, then give them access here.
              </p>
            ) : (
              <Controller
                control={form.control}
                name="portal_user_ids"
                render={({ field }) => (
                  <div className="grid gap-2 sm:grid-cols-2">
                    {members.map((m) => {
                      const checked = field.value.includes(m.user.id)
                      return (
                        <label key={m.user.id} className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm">
                          <Checkbox
                            checked={checked}
                            onCheckedChange={(c) =>
                              field.onChange(c === true ? [...field.value, m.user.id] : field.value.filter((id) => id !== m.user.id))
                            }
                          />
                          <span className="min-w-0">
                            <span className="block truncate">{m.user.full_name}</span>
                            <span className="block truncate text-xs text-muted-foreground">{m.user.email}</span>
                          </span>
                        </label>
                      )
                    })}
                  </div>
                )}
              />
            )}
          </fieldset>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Cancel</Button>
            <Button type="submit" loading={save.isPending}>{client ? 'Save' : 'Add client'}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
