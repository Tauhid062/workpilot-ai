import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { FormField } from '@/components/app/form-field'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useActiveWorkspace, useDeleteWorkspace, useLeaveWorkspace, useUpdateWorkspace } from '@/features/workspace/api'
import { errorMessage, handleFormError } from '@/lib/errors'
import { timeZones } from '@/lib/timezones'

const schema = z.object({
  name: z.string().trim().min(2, { error: 'Use at least 2 characters.' }).max(120),
  website: z.union([z.literal(''), z.url({ error: 'Enter a full address, like https://example.com.' })]),
  work_type: z.string().trim().max(120),
  timezone: z.string().min(1),
  currency: z.string().trim().regex(/^[A-Za-z]{3}$/, { error: 'Use a 3-letter code, like USD.' }),
})
type Values = z.infer<typeof schema>

const PLAN_LABELS: Record<string, string> = {
  free: 'Free',
  freelancer: 'Freelancer',
  professional: 'Professional',
  agency: 'Agency',
  enterprise: 'Enterprise',
}

export function WorkspaceSettingsPage() {
  const { workspace } = useActiveWorkspace()
  const ws = workspace!
  const org = ws.organization
  const canManage = ws.permissions.includes('organization.manage')
  const canDelete = ws.permissions.includes('organization.delete')
  const update = useUpdateWorkspace(org.id)
  const del = useDeleteWorkspace(org.id)
  const leave = useLeaveWorkspace(org.id)
  const navigate = useNavigate()
  const zones = useMemo(timeZones, [])

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    values: { name: org.name, website: org.website, work_type: org.work_type, timezone: org.timezone || 'UTC', currency: org.currency || 'USD' },
  })
  const e = form.formState.errors
  const onSubmit = form.handleSubmit((v) =>
    update.mutate(
      { ...v, currency: v.currency.toUpperCase() },
      {
        onSuccess: () => toast.success('Workspace saved.'),
        onError: (err) => handleFormError(err, form.setError, ['name', 'website', 'work_type', 'timezone', 'currency']),
      },
    ),
  )

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <CardTitle>Workspace</CardTitle>
            <Badge variant="neutral">{PLAN_LABELS[org.plan] ?? org.plan} plan</Badge>
            <Badge variant="outline">{org.kind === 'freelancer' ? 'Freelancer' : 'Company'}</Badge>
          </div>
          <CardDescription>{canManage ? 'Details your team and clients see.' : 'Only owners can change these details.'}</CardDescription>
        </CardHeader>
        <form onSubmit={onSubmit} noValidate>
          <fieldset disabled={!canManage}>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <FormField id="w-name" label="Name" error={e.name?.message}>
                <Input id="w-name" {...form.register('name')} />
              </FormField>
              <FormField id="w-web" label="Website" error={e.website?.message}>
                <Input id="w-web" type="url" placeholder="https://" {...form.register('website')} />
              </FormField>
              <FormField id="w-work" label="Type of work" error={e.work_type?.message}>
                <Input id="w-work" placeholder="Software development" {...form.register('work_type')} />
              </FormField>
              <FormField id="w-cur" label="Currency" error={e.currency?.message}>
                <Input id="w-cur" maxLength={3} className="uppercase" {...form.register('currency')} />
              </FormField>
              <FormField id="w-tz" label="Time zone" className="sm:col-span-2">
                <Select value={form.watch('timezone')} onValueChange={(v) => form.setValue('timezone', v, { shouldDirty: true })} disabled={!canManage}>
                  <SelectTrigger id="w-tz">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {zones.map((z) => (
                      <SelectItem key={z} value={z}>
                        {z.replaceAll('_', ' ')}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </FormField>
            </CardContent>
          </fieldset>
          {canManage && (
            <CardFooter className="justify-end">
              <Button type="submit" loading={update.isPending} disabled={!form.formState.isDirty}>
                Save changes
              </Button>
            </CardFooter>
          )}
        </form>
      </Card>

      <Card className="border-destructive/30">
        <CardHeader>
          <CardTitle>Danger zone</CardTitle>
          <CardDescription>These take effect right away.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-medium">Leave this workspace</p>
              <p className="text-[13px] text-muted-foreground">You lose access until someone invites you again.</p>
            </div>
            <ConfirmDialog
              trigger={<Button variant="outline">Leave</Button>}
              title={`Leave ${org.name}?`}
              description="You'll lose access to its projects and data. If you're the last owner, transfer ownership first."
              confirmLabel="Leave workspace"
              onConfirm={() =>
                leave.mutateAsync().then(
                  () => {
                    toast.success(`You left ${org.name}.`)
                    navigate('/app')
                  },
                  (err) => {
                    toast.error(errorMessage(err))
                    throw err
                  },
                )
              }
            />
          </div>
          {canDelete && (
            <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
              <div>
                <p className="text-sm font-medium">Delete this workspace</p>
                <p className="text-[13px] text-muted-foreground">Everyone loses access. Members and invitations are removed.</p>
              </div>
              <ConfirmDialog
                trigger={<Button variant="destructive">Delete workspace</Button>}
                title={`Delete ${org.name}?`}
                description={`All ${ws.member_count ?? ''} members lose access right away.`}
                confirmLabel="Delete workspace"
                onConfirm={() =>
                  del.mutateAsync().then(
                    () => {
                      toast.success(`${org.name} was deleted.`)
                      navigate('/app')
                    },
                    (err) => {
                      toast.error(errorMessage(err))
                      throw err
                    },
                  )
                }
              />
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
