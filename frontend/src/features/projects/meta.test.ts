import { describe, expect, it } from 'vitest'
import { describeActivity } from './meta'
import { diffDays, monthGrid, parseDay, toDay } from '@/lib/dates'

describe('activity sentences', () => {
  it('describes a status change', () => {
    expect(describeActivity({ verb: 'task.updated', field: 'status', from_value: 'To do', to_value: 'Done' })).toBe(
      'changed status from To do to Done',
    )
  })
  it('describes a new value and a cleared value', () => {
    expect(describeActivity({ verb: 'task.updated', field: 'due_date', from_value: '', to_value: '2027-01-02' })).toBe(
      'set due date to 2027-01-02',
    )
    expect(describeActivity({ verb: 'task.updated', field: 'assignee', from_value: 'Nadia', to_value: '' })).toBe(
      'cleared assignee (was Nadia)',
    )
  })
})

describe('calendar dates', () => {
  it('round-trips a day without shifting', () => {
    expect(toDay(parseDay('2027-03-01'))).toBe('2027-03-01')
    expect(diffDays(parseDay('2027-03-01'), parseDay('2027-02-27'))).toBe(2)
  })
  it('builds a Monday-first month grid', () => {
    const grid = monthGrid(2026, 11) // December 2026 starts on a Tuesday
    expect(grid).toHaveLength(42)
    expect(toDay(grid[0])).toBe('2026-11-30')
    expect(grid[0].getDay()).toBe(1)
  })
})
