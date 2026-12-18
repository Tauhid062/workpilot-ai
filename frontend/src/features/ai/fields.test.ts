import { describe, expect, it } from 'vitest'
import { blankItem, itemId, keptCount, SECTION_FIELDS } from './fields'

describe('requirement item helpers', () => {
  it('uses ids for objects and positions for strings', () => {
    expect(itemId({ id: 'ab12', title: 'Login' }, 3)).toBe('ab12')
    expect(itemId('Who signs off?', 2)).toBe('2')
  })

  it('counts what survives rejection', () => {
    const items = [{ id: 'a' }, { id: 'b' }, { id: 'c' }]
    expect(keptCount(items, { b: 'rejected', c: 'accepted' })).toBe(2)
    expect(keptCount(items, undefined)).toBe(3)
  })

  it('builds blank items that match the section shape', () => {
    expect(blankItem(SECTION_FIELDS.tasks)).toEqual({ title: '', module: '', phase: '', estimate_hours: 0, priority: 'low' })
  })
})
