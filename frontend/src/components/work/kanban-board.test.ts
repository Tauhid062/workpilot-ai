import { describe, expect, it } from 'vitest'
import type { Task } from '@/types/work'
import { groupByStatus, neighboursOf } from './kanban-board'

const task = (id: string, status: Task['status'], position: number) => ({ id, status, position }) as Task

describe('board helpers', () => {
  it('groups tasks into every column, in position order', () => {
    const cols = groupByStatus([task('b', 'todo', 2048), task('a', 'todo', 1024), task('c', 'done', 1)])
    expect(cols.todo.map((t) => t.id)).toEqual(['a', 'b'])
    expect(cols.done.map((t) => t.id)).toEqual(['c'])
    expect(cols.backlog).toEqual([])
    expect(Object.keys(cols)).toEqual(['backlog', 'todo', 'in_progress', 'review', 'done'])
  })

  it('finds the cards either side of a dropped card', () => {
    const col = [task('a', 'todo', 1), task('b', 'todo', 2), task('c', 'todo', 3)]
    expect(neighboursOf(col, 'a')).toEqual({ after_id: null, before_id: 'b' })
    expect(neighboursOf(col, 'b')).toEqual({ after_id: 'a', before_id: 'c' })
    expect(neighboursOf(col, 'c')).toEqual({ after_id: 'b', before_id: null })
    expect(neighboursOf([task('x', 'review', 1)], 'x')).toEqual({ after_id: null, before_id: null })
  })
})
