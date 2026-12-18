import { Bell } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useNavigate } from 'react-router'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { useNotificationSocket } from '@/features/notifications/api'
import { useMarkRead, useNotifications, useUnreadCount } from '@/features/workflows/api'
import { useActiveWorkspace } from '@/features/workspace/api'
import { cn, timeAgo } from '@/lib/utils'

/** In-app notifications for the active workspace. New ones arrive live over a websocket. */
export function NotificationBell() {
  const { workspace } = useActiveWorkspace()
  const orgId = workspace?.organization.id
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const count = useUnreadCount(orgId)
  const list = useNotifications(orgId, open)
  const mark = useMarkRead(orgId)
  const unread = count.data?.unread ?? 0
  const openLink = useCallback((link: string) => navigate(link), [navigate])
  useNotificationSocket(orgId, openLink)

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'} className="relative">
          <Bell />
          {unread > 0 && (
            <span className="absolute -top-0.5 -right-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-destructive px-1 text-[10px] font-semibold text-white">
              {unread > 9 ? '9+' : unread}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <div className="flex items-center justify-between pr-1">
          <DropdownMenuLabel>Notifications</DropdownMenuLabel>
          <span className="flex items-center gap-1">
            {unread > 0 && (
              <Button variant="link" size="sm" className="h-6 px-1 text-xs" onClick={() => mark.mutate('all')}>Mark all read</Button>
            )}
            <Button variant="link" size="sm" className="h-6 px-1 text-xs text-muted-foreground" onClick={() => navigate('/app/settings/notifications')}>Settings</Button>
          </span>
        </div>
        <DropdownMenuSeparator />
        {!orgId ? (
          <p className="px-3 py-6 text-center text-[13px] text-muted-foreground">Open a workspace to see its notifications.</p>
        ) : list.isLoading ? (
          <p className="px-3 py-6 text-center text-[13px] text-muted-foreground">Loading…</p>
        ) : list.isError ? (
          <p className="px-3 py-6 text-center text-[13px] text-destructive">Couldn't load notifications.</p>
        ) : !list.data?.results.length ? (
          <p className="px-3 py-6 text-center text-[13px] text-muted-foreground">You're all caught up.</p>
        ) : (
          <div className="max-h-96 overflow-y-auto">
            {list.data.results.map((n) => (
              <DropdownMenuItem
                key={n.id}
                className="flex-col items-start gap-0.5 py-2"
                onSelect={() => {
                  if (!n.is_read) mark.mutate(n.id)
                  if (n.link) navigate(n.link)
                }}
              >
                <span className={cn('flex w-full items-start gap-2 text-[13px]', !n.is_read && 'font-medium')}>
                  {!n.is_read && <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-primary" aria-label="Unread" />}
                  <span className="min-w-0 flex-1">{n.title}</span>
                </span>
                {n.body && <span className="line-clamp-2 text-xs text-muted-foreground">{n.body}</span>}
                <span className="text-[11px] text-muted-foreground">{timeAgo(n.created_at)}</span>
              </DropdownMenuItem>
            ))}
          </div>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
