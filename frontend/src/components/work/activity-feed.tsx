import { History } from 'lucide-react'
import { EmptyState } from '@/components/app/states'
import { UserAvatar } from '@/components/ui/avatar'
import { describeActivity } from '@/features/projects/meta'
import { timeAgo } from '@/lib/utils'
import type { Activity } from '@/types/work'

/** A plain feed of who changed what. `onOpenTask` makes task codes clickable. */
export function ActivityFeed({ items, onOpenTask, showProject = false, emptyText = 'Nothing has happened here yet.' }: {
  items: Activity[]
  onOpenTask?: (id: string) => void
  showProject?: boolean
  emptyText?: string
}) {
  if (items.length === 0) return <EmptyState icon={History} title="No activity yet" description={emptyText} className="py-8" />
  return (
    <ol className="space-y-3">
      {items.map((a) => (
        <li key={a.id} className="flex gap-3 text-sm">
          <UserAvatar name={a.actor?.full_name ?? 'System'} src={a.actor?.avatar_url || undefined} className="mt-0.5 size-7 shrink-0" />
          <div className="min-w-0">
            <p className="leading-snug">
              <span className="font-medium">{a.actor?.full_name ?? 'Someone'}</span> {describeActivity(a)}
              {a.task_code && (
                <>
                  {' '}
                  {onOpenTask && a.task ? (
                    <button type="button" className="font-medium text-primary hover:underline" onClick={() => onOpenTask(a.task!)}>
                      {a.task_code}
                    </button>
                  ) : (
                    <span className="font-medium">{a.task_code}</span>
                  )}
                  {a.task_title && <span className="text-muted-foreground"> {a.task_title}</span>}
                </>
              )}
            </p>
            <p className="text-xs text-muted-foreground">
              {timeAgo(a.created_at)}
              {showProject && <> · {a.project_name}</>}
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}
