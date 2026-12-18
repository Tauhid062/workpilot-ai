import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'
import { FormField } from '@/components/app/form-field'
import { ROLE_LABELS } from '@/components/app/role-badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { useInvite } from '@/features/team/api'
import { handleFormError } from '@/lib/errors'
import type { RoleKey } from '@/types/api'

const schema = z.object({
  email: z.email({ error: 'Enter a valid email address.' }),
  role: z.string().min(1, { error: 'Pick a role.' }),
  message: z.string().max(500).optional(),
})
type Values = z.infer<typeof schema>

export function InviteDialog({ orgId, orgName, roles, open, onOpenChange }: {
  orgId: string
  orgName: string
  roles: RoleKey[]
  open: boolean
  onOpenChange: (o: boolean) => void
}) {
  const invite = useInvite(orgId)
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: '', role: roles.includes('developer') ? 'developer' : roles[0] ?? '', message: '' },
  })

  const onSubmit = form.handleSubmit((v) =>
    invite.mutate(
      { email: v.email, role: v.role as RoleKey, message: v.message?.trim() || undefined },
      {
        onSuccess: (inv) => {
          toast.success(`Invitation sent to ${inv.email}.`)
          form.reset({ email: '', role: v.role, message: '' })
          onOpenChange(false)
        },
        onError: (e) => handleFormError(e, form.setError, ['email', 'role', 'message']),
      },
    ),
  )

  return (
    <Dialog open={open} onOpenChange={(o) => !invite.isPending && onOpenChange(o)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Invite to {orgName}</DialogTitle>
          <DialogDescription>They'll get an email with a link to join. Invitations expire after 7 days.</DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="space-y-4">
          <FormField id="invite-email" label="Email" error={form.formState.errors.email?.message}>
            <Input id="invite-email" type="email" autoFocus placeholder="name@company.com" {...form.register('email')} />
          </FormField>
          <FormField id="invite-role" label="Role" error={form.formState.errors.role?.message}>
            <Select value={form.watch('role')} onValueChange={(v) => form.setValue('role', v, { shouldValidate: true })}>
              <SelectTrigger id="invite-role">
                <SelectValue placeholder="Pick a role" />
              </SelectTrigger>
              <SelectContent>
                {roles.map((r) => (
                  <SelectItem key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </FormField>
          <FormField id="invite-message" label="Personal note (optional)" error={form.formState.errors.message?.message}>
            <Textarea id="invite-message" rows={3} placeholder="Looking forward to working together." {...form.register('message')} />
          </FormField>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)} disabled={invite.isPending}>
              Cancel
            </Button>
            <Button type="submit" loading={invite.isPending}>
              Send invitation
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
