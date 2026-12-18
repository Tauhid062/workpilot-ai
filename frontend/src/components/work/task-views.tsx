import { ChevronLeft, ChevronRight, Diamond, MessageSquare, Plus } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { addDays, diffDays, formatDay, monthGrid, parseDay, startOfWeek, toDay, today } from '@/lib/dates'
import { cn } from '@/lib/utils'
import type { Milestone, Task } from '@/types/work'
import { Assignee, DueDate, PriorityIcon, ProjectDot, TaskStatusPill } from './bits'

// --- list ----------------------------------------------------------------------
export function TaskListView({ tasks, onOpen, showProject = false }: { tasks: Task[]; onOpen: (id: string) => void; showProject?: boolean }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-24">Key</TableHead>
            <TableHead>Title</TableHead>
            {showProject && <TableHead>Project</TableHead>}
            <TableHead>Status</TableHead>
            <TableHead className="w-10"><span className="sr-only">Priority</span></TableHead>
            <TableHead>Assignee</TableHead>
            <TableHead>Due</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tasks.map((t) => (
            <TableRow key={t.id} className="cursor-pointer" onClick={() => onOpen(t.id)}>
              <TableCell className="font-mono text-xs text-muted-foreground">{t.code}</TableCell>
              <TableCell>
                <button
                  type="button"
                  className="text-left font-medium hover:underline focus-visible:underline focus-visible:outline-none"
                  onClick={(e) => {
                    e.stopPropagation()
                    onOpen(t.id)
                  }}
                >
                  {t.title}
                </button>
                <span className="ml-2 inline-flex items-center gap-2 text-xs text-muted-foreground">
                  {t.subtask_count > 0 && <span>{t.subtask_done}/{t.subtask_count}</span>}
                  {t.comment_count > 0 && (
                    <span className="inline-flex items-center gap-0.5">
                      <MessageSquare className="size-3" />
                      {t.comment_count}
                    </span>
                  )}
                </span>
              </TableCell>
              {showProject && (
                <TableCell>
                  <span className="inline-flex items-center gap-1.5 text-sm">
                    <ProjectDot color={t.project.color} />
                    {t.project.name}
                  </span>
                </TableCell>
              )}
              <TableCell><TaskStatusPill status={t.status} /></TableCell>
              <TableCell><PriorityIcon priority={t.priority} /></TableCell>
              <TableCell>
                <span className="inline-flex items-center gap-2 text-sm">
                  <Assignee user={t.assignee} />
                  <span className="hidden text-muted-foreground lg:inline">{t.assignee?.full_name ?? 'Unassigned'}</span>
                </span>
              </TableCell>
              <TableCell><DueDate date={t.due_date} done={t.status === 'done'} /></TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

// --- timeline ------------------------------------------------------------------
const DAY_PX = 28

/** Bars from each task's start to due date, with milestones as diamonds.
 * Tasks with only one date get a one-day bar; tasks with neither are listed
 * underneath so nothing silently disappears. */
export function TimelineView({ tasks, milestones = [], onOpen }: { tasks: Task[]; milestones?: Milestone[]; onOpen: (id: string) => void }) {
  const dated = tasks.filter((t) => t.start_date || t.due_date)
  const undated = tasks.filter((t) => !t.start_date && !t.due_date)

  const range = useMemo(() => {
    const days = [
      ...dated.flatMap((t) => [t.start_date, t.due_date]),
      ...milestones.map((m) => m.due_date),
      today(),
    ].filter(Boolean) as string[]
    days.sort()
    const start = startOfWeek(addDays(parseDay(days[0]), -3))
    const end = addDays(parseDay(days[days.length - 1]), 7)
    return { start, count: Math.max(diffDays(end, start), 28) }
  }, [dated, milestones])

  const x = (day: string) => diffDays(parseDay(day), range.start) * DAY_PX
  const weeks = Array.from({ length: Math.ceil(range.count / 7) }, (_, i) => addDays(range.start, i * 7))
  const width = range.count * DAY_PX
  const sorted = [...dated].sort((a, b) => (a.start_date ?? a.due_date!).localeCompare(b.start_date ?? b.due_date!))

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded-xl border bg-card">
        <div className="flex min-w-max">
          <div className="sticky left-0 z-10 w-56 shrink-0 border-r bg-card">
            <div className="h-9 border-b px-3 text-xs leading-9 font-medium text-muted-foreground">Task</div>
            {milestones.length > 0 && <div className="h-8 border-b px-3 text-xs leading-8 text-muted-foreground">Milestones</div>}
            {sorted.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => onOpen(t.id)}
                className="block h-9 w-full truncate border-b px-3 text-left text-sm hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
                title={t.title}
              >
                <span className="mr-1.5 font-mono text-[11px] text-muted-foreground">{t.code}</span>
                {t.title}
              </button>
            ))}
          </div>
          <div className="relative" style={{ width }}>
            <div className="flex h-9 border-b">
              {weeks.map((w) => (
                <div key={toDay(w)} className="shrink-0 border-r px-2 text-xs leading-9 text-muted-foreground" style={{ width: 7 * DAY_PX }}>
                  {formatDay(toDay(w))}
                </div>
              ))}
            </div>
            <div className="pointer-events-none absolute top-9 bottom-0 w-px bg-primary/60" style={{ left: x(today()) + DAY_PX / 2 }} aria-hidden />
            {milestones.length > 0 && (
              <div className="relative h-8 border-b">
                {milestones.filter((m) => m.due_date).map((m) => (
                  <span
                    key={m.id}
                    className="absolute top-1.5 inline-flex -translate-x-1/2 items-center gap-1 whitespace-nowrap text-[11px]"
                    style={{ left: x(m.due_date!) + DAY_PX / 2 }}
                    title={`${m.title}, ${formatDay(m.due_date)}`}
                  >
                    <Diamond className={cn('size-3.5', m.status === 'done' ? 'fill-success text-success' : 'fill-warning text-warning')} />
                    <span className="max-w-32 truncate">{m.title}</span>
                  </span>
                ))}
              </div>
            )}
            {sorted.map((t) => {
              const s = t.start_date ?? t.due_date!
              const e = t.due_date ?? t.start_date!
              const left = x(s < e ? s : e)
              const w = (Math.abs(diffDays(parseDay(e), parseDay(s))) + 1) * DAY_PX
              return (
                <div key={t.id} className="relative h-9 border-b">
                  <button
                    type="button"
                    onClick={() => onOpen(t.id)}
                    className={cn(
                      'absolute top-1.5 h-6 truncate rounded-md px-2 text-left text-[11px] font-medium text-white shadow-sm',
                      t.status === 'done' && 'opacity-60',
                      t.is_overdue && 'ring-2 ring-destructive',
                    )}
                    style={{ left, width: w, background: t.project.color }}
                    title={`${t.title}: ${formatDay(s)} to ${formatDay(e)}`}
                  >
                    {w > 60 ? t.title : ''}
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      </div>
      {undated.length > 0 && (
        <div className="rounded-xl border bg-card p-4">
          <p className="mb-2 text-sm font-medium">No dates yet ({undated.length})</p>
          <div className="flex flex-wrap gap-2">
            {undated.map((t) => (
              <button key={t.id} type="button" onClick={() => onOpen(t.id)} className="rounded-md border px-2 py-1 text-xs hover:bg-accent">
                <span className="font-mono text-muted-foreground">{t.code}</span> {t.title}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// --- calendar ------------------------------------------------------------------
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function CalendarView({ tasks, onOpen, onAdd }: { tasks: Task[]; onOpen: (id: string) => void; onAdd?: (day: string) => void }) {
  const now = new Date()
  const [cursor, setCursor] = useState({ y: now.getFullYear(), m: now.getMonth() })
  const days = monthGrid(cursor.y, cursor.m)
  const byDay = useMemo(() => {
    const map = new Map<string, Task[]>()
    for (const t of tasks) if (t.due_date) map.set(t.due_date, [...(map.get(t.due_date) ?? []), t])
    return map
  }, [tasks])
  const shift = (n: number) => setCursor((c) => {
    const d = new Date(c.y, c.m + n, 1)
    return { y: d.getFullYear(), m: d.getMonth() }
  })
  const todayStr = today()
  const label = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(new Date(cursor.y, cursor.m, 1))

  return (
    <div className="rounded-xl border bg-card">
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <h3 className="text-sm font-semibold">{label}</h3>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="icon" onClick={() => shift(-1)} aria-label="Previous month"><ChevronLeft /></Button>
          <Button variant="outline" size="sm" onClick={() => setCursor({ y: now.getFullYear(), m: now.getMonth() })}>Today</Button>
          <Button variant="ghost" size="icon" onClick={() => shift(1)} aria-label="Next month"><ChevronRight /></Button>
        </div>
      </div>
      <div className="grid grid-cols-7 border-b text-center text-xs text-muted-foreground">
        {WEEKDAYS.map((d) => <div key={d} className="py-1.5">{d}</div>)}
      </div>
      <div className="grid grid-cols-7">
        {days.map((d) => {
          const key = toDay(d)
          const inMonth = d.getMonth() === cursor.m
          const items = byDay.get(key) ?? []
          return (
            <div key={key} className={cn('group min-h-24 border-r border-b p-1.5 [&:nth-child(7n)]:border-r-0', !inMonth && 'bg-muted/40')}>
              <div className="mb-1 flex items-center justify-between">
                <span
                  className={cn(
                    'inline-flex size-6 items-center justify-center rounded-full text-xs',
                    !inMonth && 'text-muted-foreground',
                    key === todayStr && 'bg-primary font-semibold text-primary-foreground',
                  )}
                >
                  {d.getDate()}
                </span>
                {onAdd && (
                  <button
                    type="button"
                    onClick={() => onAdd(key)}
                    className="rounded p-0.5 text-muted-foreground opacity-0 group-hover:opacity-100 hover:bg-accent focus-visible:opacity-100"
                    aria-label={`Add a task due ${formatDay(key, { month: 'long', day: 'numeric' })}`}
                  >
                    <Plus className="size-3.5" />
                  </button>
                )}
              </div>
              <div className="space-y-1">
                {items.slice(0, 3).map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => onOpen(t.id)}
                    className={cn(
                      'flex w-full items-center gap-1 truncate rounded px-1 py-0.5 text-left text-[11px] hover:bg-accent',
                      t.status === 'done' && 'text-muted-foreground line-through',
                    )}
                    title={t.title}
                  >
                    <ProjectDot color={t.project.color} className="size-2" />
                    <span className="truncate">{t.title}</span>
                  </button>
                ))}
                {items.length > 3 && <p className="px-1 text-[11px] text-muted-foreground">+{items.length - 3} more</p>}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
