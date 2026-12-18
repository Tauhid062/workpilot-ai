import {
  closestCorners,
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { CheckSquare, MessageSquare, Plus } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { useMoveTask } from '@/features/projects/api'
import { TASK_STATUSES } from '@/features/projects/meta'
import { errorMessage } from '@/lib/errors'
import { cn } from '@/lib/utils'
import type { Task, TaskStatus } from '@/types/work'
import { Assignee, DueDate, PriorityIcon, ProjectDot } from './bits'

type Columns = Record<TaskStatus, Task[]>

export function groupByStatus(tasks: Task[]): Columns {
  const cols = Object.fromEntries(TASK_STATUSES.map((s) => [s.value, [] as Task[]])) as unknown as Columns
  for (const t of [...tasks].sort((a, b) => a.position - b.position)) cols[t.status].push(t)
  return cols
}

const canDrag = (t: Task) => t.editable_fields.includes('*') || t.editable_fields.includes('status')

/** Where a card was dropped, as the neighbours the API needs. */
export function neighboursOf(column: Task[], id: string) {
  const i = column.findIndex((t) => t.id === id)
  return { after_id: i > 0 ? column[i - 1].id : null, before_id: i >= 0 && i < column.length - 1 ? column[i + 1].id : null }
}

export function KanbanBoard({ orgId, tasks, onOpen, onAdd, showProject = false }: {
  orgId: string
  tasks: Task[]
  onOpen: (id: string) => void
  onAdd?: (status: TaskStatus) => void
  showProject?: boolean
}) {
  const move = useMoveTask(orgId)
  const [columns, setColumns] = useState<Columns>(() => groupByStatus(tasks))
  const [activeId, setActiveId] = useState<string | null>(null)
  const dragging = useRef(false)
  const startStatus = useRef<TaskStatus | null>(null)

  // Follow server data, except mid-drag.
  useEffect(() => {
    if (!dragging.current) setColumns(groupByStatus(tasks))
  }, [tasks])

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
      // Space picks a card up and drops it; Enter opens it.
      keyboardCodes: { start: ['Space'], cancel: ['Escape'], end: ['Space'] },
    }),
  )
  const byId = useMemo(() => new Map(tasks.map((t) => [t.id, t])), [tasks])

  const findColumn = (id: string): TaskStatus | null => {
    if ((TASK_STATUSES as { value: string }[]).some((s) => s.value === id)) return id as TaskStatus
    for (const s of TASK_STATUSES) if (columns[s.value].some((t) => t.id === id)) return s.value
    return null
  }

  const onDragStart = (e: DragStartEvent) => {
    dragging.current = true
    setActiveId(String(e.active.id))
    startStatus.current = findColumn(String(e.active.id))
  }

  const onDragOver = (e: DragOverEvent) => {
    const { active, over } = e
    if (!over) return
    const from = findColumn(String(active.id))
    const to = findColumn(String(over.id))
    if (!from || !to || from === to) return
    setColumns((prev) => {
      const moving = prev[from].find((t) => t.id === active.id)
      if (!moving) return prev
      const target = prev[to]
      const overIndex = target.findIndex((t) => t.id === over.id)
      const index = overIndex >= 0 ? overIndex : target.length
      return {
        ...prev,
        [from]: prev[from].filter((t) => t.id !== active.id),
        [to]: [...target.slice(0, index), { ...moving, status: to }, ...target.slice(index)],
      }
    })
  }

  const onDragEnd = (e: DragEndEvent) => {
    const { active, over } = e
    const id = String(active.id)
    setActiveId(null)
    dragging.current = false
    if (!over) {
      setColumns(groupByStatus(tasks))
      return
    }
    const to = findColumn(String(over.id))
    if (!to) return
    let column = columns[to]
    const from = column.findIndex((t) => t.id === id)
    const overIndex = column.findIndex((t) => t.id === over.id)
    if (from >= 0 && overIndex >= 0 && from !== overIndex) {
      const next = [...column]
      const [item] = next.splice(from, 1)
      next.splice(overIndex, 0, item)
      column = next
      setColumns((prev) => ({ ...prev, [to]: next }))
    }
    const original = byId.get(id)
    const n = neighboursOf(column, id)
    const unchanged =
      original?.status === to &&
      startStatus.current === to &&
      neighboursOf(groupByStatus(tasks)[to], id).after_id === n.after_id
    if (unchanged) return
    move.mutate(
      { id, status: to, ...n },
      {
        onError: (err) => {
          toast.error(errorMessage(err))
          setColumns(groupByStatus(tasks))
        },
      },
    )
  }

  const active = activeId ? byId.get(activeId) : null

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={closestCorners}
      onDragStart={onDragStart}
      onDragOver={onDragOver}
      onDragEnd={onDragEnd}
      onDragCancel={() => {
        dragging.current = false
        setActiveId(null)
        setColumns(groupByStatus(tasks))
      }}
      accessibility={{
        screenReaderInstructions: {
          draggable: 'Press space to pick up a card. Use the arrow keys to move it, space to drop it, or escape to cancel.',
        },
      }}
    >
      <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-4 sm:mx-0 sm:px-0" role="list" aria-label="Task board">
        {TASK_STATUSES.map((s) => (
          <Column key={s.value} status={s.value} label={s.label} dot={s.dot} tasks={columns[s.value]} onOpen={onOpen} onAdd={onAdd} showProject={showProject} />
        ))}
      </div>
      <DragOverlay>{active ? <Card task={active} overlay showProject={showProject} /> : null}</DragOverlay>
    </DndContext>
  )
}

function Column({ status, label, dot, tasks, onOpen, onAdd, showProject }: {
  status: TaskStatus
  label: string
  dot: string
  tasks: Task[]
  onOpen: (id: string) => void
  onAdd?: (status: TaskStatus) => void
  showProject: boolean
}) {
  const { setNodeRef, isOver } = useDroppable({ id: status })
  return (
    <section role="listitem" aria-label={label} className="flex w-72 shrink-0 flex-col rounded-xl bg-muted/50">
      <header className="flex items-center gap-2 px-3 pt-3 pb-2">
        <span className={cn('size-2 rounded-full', dot)} />
        <h3 className="text-[13px] font-semibold">{label}</h3>
        <span className="text-xs text-muted-foreground">{tasks.length}</span>
        {onAdd && (
          <button
            type="button"
            className="ml-auto cursor-pointer rounded p-0.5 text-muted-foreground hover:bg-accent hover:text-foreground"
            onClick={() => onAdd(status)}
            aria-label={`Add a task to ${label}`}
          >
            <Plus className="size-4" />
          </button>
        )}
      </header>
      <SortableContext id={status} items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
        <div ref={setNodeRef} className={cn('flex min-h-24 flex-1 flex-col gap-2 rounded-b-xl px-2 pb-2 transition-colors', isOver && 'bg-primary-soft/40')}>
          {tasks.map((t) => (
            <SortableCard key={t.id} task={t} onOpen={onOpen} showProject={showProject} />
          ))}
          {tasks.length === 0 && <p className="px-1 py-6 text-center text-xs text-muted-foreground">No tasks</p>}
        </div>
      </SortableContext>
    </section>
  )
}

function SortableCard({ task, onOpen, showProject }: { task: Task; onOpen: (id: string) => void; showProject: boolean }) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: task.id,
    disabled: !canDrag(task),
  })
  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(isDragging && 'opacity-40')}
      {...attributes}
      {...listeners}
      aria-roledescription={canDrag(task) ? 'draggable task' : 'task'}
      onKeyDown={(e) => {
        if (e.key === 'Enter') onOpen(task.id)
        listeners?.onKeyDown?.(e)
      }}
    >
      <Card task={task} onOpen={() => onOpen(task.id)} showProject={showProject} />
    </div>
  )
}

function Card({ task, onOpen, overlay, showProject }: { task: Task; onOpen?: () => void; overlay?: boolean; showProject?: boolean }) {
  return (
    <article
      onClick={onOpen}
      className={cn(
        'group cursor-pointer rounded-lg border bg-card p-3 shadow-xs transition hover:border-primary/40 hover:shadow-sm',
        overlay && 'rotate-1 cursor-grabbing shadow-pop',
      )}
    >
      <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
        {showProject && <ProjectDot color={task.project.color} className="size-2" />}
        {task.code}
        <span className="ml-auto">
          <PriorityIcon priority={task.priority} />
        </span>
      </div>
      <p className="text-[13px] leading-snug font-medium">{task.title}</p>
      {task.labels.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {task.labels.map((l) => (
            <Badge key={l} variant="neutral" className="text-[10px]">
              {l}
            </Badge>
          ))}
        </div>
      )}
      <div className="mt-2.5 flex items-center gap-2.5">
        <DueDate date={task.due_date} done={task.status === 'done'} />
        {task.subtask_count > 0 && (
          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
            <CheckSquare className="size-3" /> {task.subtask_done}/{task.subtask_count}
          </span>
        )}
        {task.comment_count > 0 && (
          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
            <MessageSquare className="size-3" /> {task.comment_count}
          </span>
        )}
        <span className="ml-auto">
          <Assignee user={task.assignee} />
        </span>
      </div>
    </article>
  )
}
