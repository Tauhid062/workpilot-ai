import { AlertCircle, ArrowDown, ArrowUp, CalendarDays, ChevronsUp, Minus } from 'lucide-react'
import { UserAvatar } from '@/components/ui/avatar'
import { Badge } from '@/components/ui/badge'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { PRIORITY_META, PROJECT_STATUS_META, TASK_STATUSES } from '@/features/projects/meta'
import { formatDay, relativeDay, today } from '@/lib/dates'
import { cn } from '@/lib/utils'
import type { Priority, ProjectStatus, TaskStatus, UserMini } from '@/types/work'

export function ProjectStatusBadge({ status }: { status: ProjectStatus }) {
  const meta = PROJECT_STATUS_META[status]
  return <Badge variant={meta.variant}>{meta.label}</Badge>
}

export function TaskStatusPill({ status, className }: { status: TaskStatus; className?: string }) {
  const meta = TASK_STATUSES.find((s) => s.value === status)!
  return (
    <span className={cn('inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground', className)}>
      <span className={cn('size-2 rounded-full', meta.dot)} />
      {meta.label}
    </span>
  )
}

const PRIORITY_ICON = { urgent: ChevronsUp, high: ArrowUp, medium: Minus, low: ArrowDown }

export function PriorityIcon({ priority, withLabel = false }: { priority: Priority; withLabel?: boolean }) {
  const meta = PRIORITY_META[priority]
  const Icon = PRIORITY_ICON[priority]
  const icon = <Icon className={cn('size-3.5 shrink-0', meta.className)} aria-label={`${meta.label} priority`} />
  if (withLabel)
    return (
      <span className="inline-flex items-center gap-1 text-xs">
        {icon}
        {meta.label}
      </span>
    )
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex">{icon}</span>
      </TooltipTrigger>
      <TooltipContent>{meta.label} priority</TooltipContent>
    </Tooltip>
  )
}

export function DueDate({ date, done, className }: { date: string | null; done?: boolean; className?: string }) {
  if (!date) return null
  const overdue = !done && date < today()
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          className={cn(
            'inline-flex items-center gap-1 text-xs whitespace-nowrap text-muted-foreground',
            overdue && 'font-medium text-destructive',
            className,
          )}
        >
          {overdue ? <AlertCircle className="size-3" /> : <CalendarDays className="size-3" />}
          {formatDay(date)}
        </span>
      </TooltipTrigger>
      <TooltipContent>
        {overdue ? 'Overdue: ' : 'Due '}
        {relativeDay(date)}
      </TooltipContent>
    </Tooltip>
  )
}

export function Progress({ value, className, color }: { value: number; className?: string; color?: string }) {
  return (
    <div
      className={cn('h-1.5 overflow-hidden rounded-full bg-muted', className)}
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div className="h-full rounded-full bg-primary transition-[width]" style={{ width: `${value}%`, background: color }} />
    </div>
  )
}

export function Assignee({ user, size = 'sm' }: { user: UserMini | null; size?: 'sm' | 'md' }) {
  const cls = size === 'sm' ? 'size-6' : 'size-8'
  if (!user)
    return (
      <span className={cn('inline-flex items-center justify-center rounded-full border border-dashed text-[10px] text-muted-foreground', cls)} aria-label="Unassigned">
        ?
      </span>
    )
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="inline-flex">
          <UserAvatar name={user.full_name} src={user.avatar_url || undefined} className={cls} />
        </span>
      </TooltipTrigger>
      <TooltipContent>{user.full_name}</TooltipContent>
    </Tooltip>
  )
}

export function ProjectDot({ color, className }: { color: string; className?: string }) {
  return <span className={cn('inline-block size-2.5 shrink-0 rounded-sm', className)} style={{ background: color }} />
}
