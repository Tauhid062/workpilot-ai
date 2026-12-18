import { CalendarDays, Copy } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ConfirmDialog } from '@/components/app/confirm-dialog'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useCalendarFeed, useCreateCalendarFeed, useRevokeCalendarFeed } from '@/features/integrations/api'
import { errorMessage } from '@/lib/errors'
import { timeAgo } from '@/lib/utils'

/** The person's private calendar URL. The server keeps only a hash, so the URL shows once. */
export function CalendarFeedCard({ orgId }: { orgId: string }) {
  const feed = useCalendarFeed(orgId)
  const create = useCreateCalendarFeed(orgId)
  const revoke = useRevokeCalendarFeed(orgId)
  const [url, setUrl] = useState<string | null>(null)
  const exists = feed.data?.exists

  const make = () =>
    create.mutateAsync().then(
      (r) => setUrl(r.url ?? null),
      (e) => toast.error(errorMessage(e)),
    )
  const copy = () => url && navigator.clipboard?.writeText(url).then(() => toast.success('Copied'))

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base"><CalendarDays className="size-4" /> Calendar feed</CardTitle>
        <CardDescription>
          Deadlines, milestones, your tasks and invoice due dates in Google Calendar, Outlook or Apple Calendar. Add the URL with
          “From URL” (Google) or “Subscribe to calendar”. Calendars refresh it on their own schedule, often every few hours.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {url ? (
          <div className="space-y-2">
            <div className="flex gap-2">
              <Input readOnly value={url} aria-label="Calendar URL" onFocus={(e) => e.currentTarget.select()} />
              <Button type="button" variant="outline" onClick={copy}><Copy className="size-4" /> Copy</Button>
            </div>
            <p className="text-xs text-muted-foreground">Keep this URL private: anyone with it can read these dates. It's shown only now.</p>
          </div>
        ) : exists ? (
          <p className="text-sm text-muted-foreground">
            Your feed is on{feed.data?.last_fetched_at ? `, last read by a calendar ${timeAgo(feed.data.last_fetched_at)}` : ''}. For a
            new URL, make a new one; the old one stops working.
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={make} disabled={create.isPending || feed.isLoading}>
            {exists ? 'Make a new URL' : 'Create my calendar URL'}
          </Button>
          {exists && (
            <ConfirmDialog
              trigger={<Button type="button" variant="outline">Turn off</Button>}
              title="Turn off the calendar feed?"
              description="Calendars that use the URL stop getting updates."
              confirmLabel="Turn off"
              onConfirm={() => revoke.mutateAsync().then(() => setUrl(null), (e) => toast.error(errorMessage(e)))}
            />
          )}
        </div>
      </CardContent>
    </Card>
  )
}
