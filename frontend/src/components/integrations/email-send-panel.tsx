import { Send } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Skeleton } from '@/components/ui/skeleton'
import { useDeliveries, useDraftRecipients, useSendDraftEmail } from '@/features/integrations/api'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'

/** Send an approved draft to the client's own contacts. Recipients are limited server-side too. */
export function EmailSendPanel({ orgId, draftId }: { orgId: string; draftId: string }) {
  const info = useDraftRecipients(orgId, draftId)
  const log = useDeliveries(orgId, draftId)
  const send = useSendDraftEmail(orgId)
  const [chosen, setChosen] = useState<string[] | null>(null)

  if (info.isLoading) return <Skeleton className="h-20" />
  if (info.isError) return <p className="text-sm text-destructive">{errorMessage(info.error)}</p>
  const d = info.data!
  // Until they tick something, the client's first contact is picked.
  const picked = chosen ?? d.recipients.slice(0, 1)
  const toggle = (email: string, on: boolean) => setChosen(on ? [...picked, email] : picked.filter((e) => e !== email))

  return (
    <div className="space-y-3 rounded-md border p-3">
      <p className="text-sm font-medium">Send by email</p>
      {!d.client ? (
        <p className="text-sm text-muted-foreground">This draft isn't linked to a client, so there's no one to email. Pick a client or a client project when you write it.</p>
      ) : d.recipients.length === 0 ? (
        <p className="text-sm text-muted-foreground">{d.client} has no email address or portal users yet. Add one on the client's page.</p>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            {d.recipients.map((email) => (
              <label key={email} className="flex items-center gap-2 text-sm">
                <Checkbox checked={picked.includes(email)} onCheckedChange={(v) => toggle(email, v === true)} aria-label={email} />
                {email}
              </label>
            ))}
          </div>
          {!d.delivers && (
            <p className="text-xs text-warning">
              The server isn't set up to deliver email yet ({d.backend}). Sending only logs the message on the server. Set SMTP in the .env file to really send.
            </p>
          )}
          <div className="flex justify-end">
            <ConfirmDialog
              trigger={<Button size="sm" disabled={picked.length === 0}><Send /> Send email</Button>}
              title="Send this email?"
              description={`To ${picked.join(', ')}, from ${d.from_email}. Replies come to you.${d.delivers ? '' : ' The server only logs it for now.'}`}
              confirmLabel="Send"
              destructive={false}
              onConfirm={() =>
                send.mutateAsync({ draftId, recipients: picked }).then(
                  () => toast.success(d.delivers ? 'Email sent' : 'Logged on the server. Nothing was delivered.'),
                  (e) => { toast.error(errorMessage(e)); throw e },
                )
              }
            />
          </div>
        </>
      )}
      {(log.data?.length ?? 0) > 0 && (
        <ul className="space-y-1 border-t pt-2 text-xs text-muted-foreground" aria-label="Email log">
          {log.data!.map((x) => (
            <li key={x.id} className="flex flex-wrap items-center gap-2">
              <Badge variant={x.status === 'sent' ? 'success' : 'danger'}>{x.status === 'sent' ? 'Sent' : 'Failed'}</Badge>
              {x.recipients.join(', ')} · {x.sent_by_name} · {timeAgo(x.created_at)}
              {x.status === 'failed' && x.error && <span className="text-destructive">{x.error}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
