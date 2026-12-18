import type { Priority, ProjectStatus, TaskStatus } from '@/types/work'

export const TASK_STATUSES: { value: TaskStatus; label: string; dot: string }[] = [
  { value: 'backlog', label: 'Backlog', dot: 'bg-slate-400' },
  { value: 'todo', label: 'To do', dot: 'bg-sky-500' },
  { value: 'in_progress', label: 'In progress', dot: 'bg-amber-500' },
  { value: 'review', label: 'In review', dot: 'bg-violet-500' },
  { value: 'done', label: 'Done', dot: 'bg-emerald-500' },
]
export const TASK_STATUS_LABEL = Object.fromEntries(TASK_STATUSES.map((s) => [s.value, s.label])) as Record<TaskStatus, string>

export const PRIORITIES: { value: Priority; label: string; className: string; rank: number }[] = [
  { value: 'urgent', label: 'Urgent', className: 'text-destructive', rank: 0 },
  { value: 'high', label: 'High', className: 'text-warning', rank: 1 },
  { value: 'medium', label: 'Medium', className: 'text-info', rank: 2 },
  { value: 'low', label: 'Low', className: 'text-muted-foreground', rank: 3 },
]
export const PRIORITY_META = Object.fromEntries(PRIORITIES.map((p) => [p.value, p])) as Record<Priority, (typeof PRIORITIES)[number]>

type BadgeVariant = 'default' | 'neutral' | 'success' | 'warning' | 'danger' | 'info'
export const PROJECT_STATUSES: { value: ProjectStatus; label: string; variant: BadgeVariant }[] = [
  { value: 'planning', label: 'Planning', variant: 'info' },
  { value: 'active', label: 'Active', variant: 'default' },
  { value: 'on_hold', label: 'On hold', variant: 'warning' },
  { value: 'completed', label: 'Completed', variant: 'success' },
  { value: 'cancelled', label: 'Cancelled', variant: 'neutral' },
]
export const PROJECT_STATUS_META = Object.fromEntries(PROJECT_STATUSES.map((s) => [s.value, s])) as Record<
  ProjectStatus,
  (typeof PROJECT_STATUSES)[number]
>

export const PROJECT_COLORS = ['#6366f1', '#0ea5e9', '#10b981', '#f59e0b', '#ec4899', '#8b5cf6', '#ef4444', '#14b8a6']

/** Readable sentence for a history entry. */
export function describeActivity(a: { verb: string; field: string; from_value: string; to_value: string }): string {
  const field = a.field.replace(/_/g, ' ')
  switch (a.verb) {
    case 'project.created':
      return 'created the project'
    case 'task.created':
      return `created the task`
    case 'task.deleted':
      return `deleted “${a.from_value}”`
    case 'task.updated':
    case 'project.updated':
      if (!a.from_value) return `set ${field} to ${a.to_value || 'nothing'}`
      if (!a.to_value) return `cleared ${field} (was ${a.from_value})`
      return `changed ${field} from ${a.from_value} to ${a.to_value}`
    case 'subtask.added':
      return `added a subtask “${a.to_value}”`
    case 'subtask.completed':
      return `completed “${a.to_value}”`
    case 'subtask.reopened':
      return `reopened “${a.to_value}”`
    case 'comment.added':
      return 'commented'
    case 'milestone.created':
      return `added milestone “${a.to_value}”`
    case 'milestone.completed':
      return `completed milestone “${a.to_value}”`
    case 'member.added':
      return `added ${a.to_value} to the project`
    case 'member.removed':
      return `removed ${a.from_value} from the project`
    default:
      return a.verb.replace('.', ' ')
  }
}
