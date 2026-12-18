import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { addDays, toDay } from '@/lib/dates'
import { renderRoute } from '@/test/utils'
import type { Task } from '@/types/work'
import { CalendarView, TaskListView, TimelineView } from './task-views'

function task(over: Partial<Task>): Task {
  return {
    id: 't1', code: 'GS-1', number: 1, project: { id: 'p', name: 'Greenleaf', key: 'GS', color: '#6366f1' },
    milestone: null, milestone_title: null, title: 'Design checkout', description: '', status: 'todo', priority: 'high',
    assignee: null, reporter: null, start_date: null, due_date: null, estimate_hours: null, labels: [], position: 1,
    completed_at: null, is_overdue: false, subtask_count: 0, subtask_done: 0, comment_count: 0, editable_fields: ['*'],
    created_at: '', updated_at: '', ...over,
  }
}

describe('task views', () => {
  it('lists tasks and opens one on click', async () => {
    const onOpen = vi.fn()
    renderRoute(<TaskListView tasks={[task({ assignee: { id: 'u', full_name: 'Nadia Rahman', email: '', avatar_url: '', job_title: '' } })]} onOpen={onOpen} showProject />)
    expect(screen.getByText('GS-1')).toBeInTheDocument()
    expect(screen.getByText('Greenleaf')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Design checkout' }))
    expect(onOpen).toHaveBeenCalledWith('t1')
  })

  it('puts dated tasks on the timeline and keeps undated ones visible', () => {
    const today = new Date()
    renderRoute(
      <TimelineView
        tasks={[
          task({ id: 'a', title: 'Dated task', start_date: toDay(today), due_date: toDay(addDays(today, 4)) }),
          task({ id: 'b', code: 'GS-2', title: 'Someday task' }),
        ]}
        onOpen={() => {}}
      />,
    )
    expect(screen.getAllByTitle(/Dated task/).length).toBeGreaterThan(0)
    expect(screen.getByText('No dates yet (1)')).toBeInTheDocument()
    expect(screen.getByText('Someday task')).toBeInTheDocument()
  })

  it('shows tasks on their due day in the calendar', async () => {
    const onAdd = vi.fn()
    const day = toDay(new Date())
    renderRoute(<CalendarView tasks={[task({ due_date: day })]} onOpen={() => {}} onAdd={onAdd} />)
    expect(screen.getByRole('button', { name: 'Design checkout' })).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: /^Add a task due/ })[0])
    expect(onAdd).toHaveBeenCalledOnce()
  })
})
