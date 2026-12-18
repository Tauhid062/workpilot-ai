import { describe, expect, it } from 'vitest'
import { initials, safeRedirect } from './utils'

describe('utils', () => {
  it('keeps redirects inside the app', () => {
    expect(safeRedirect('/invite/abc', '/app')).toBe('/invite/abc')
    expect(safeRedirect('https://evil.example', '/app')).toBe('/app')
    expect(safeRedirect('//evil.example', '/app')).toBe('/app')
    expect(safeRedirect(null, '/app')).toBe('/app')
  })
  it('makes initials', () => {
    expect(initials('Amelia Hart')).toBe('AH')
  })
})
