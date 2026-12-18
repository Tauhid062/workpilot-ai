import { describe, expect, it } from 'vitest'
import { loginSchema, passwordStrength, registerSchema, resetSchema } from './schemas'

describe('auth schemas', () => {
  it('rejects a bad email and accepts a good one', () => {
    expect(loginSchema.safeParse({ email: 'nope', password: 'x' }).success).toBe(false)
    expect(loginSchema.safeParse({ email: 'a@b.co', password: 'x' }).success).toBe(true)
  })

  it('needs 8+ characters and not only digits', () => {
    const base = { full_name: 'Ada Lovelace', email: 'ada@example.com' }
    expect(registerSchema.safeParse({ ...base, password: 'short' }).success).toBe(false)
    expect(registerSchema.safeParse({ ...base, password: '1234567890' }).success).toBe(false)
    expect(registerSchema.safeParse({ ...base, password: 'analytical-engine' }).success).toBe(true)
  })

  it('makes the reset confirmation match', () => {
    const r = resetSchema.safeParse({ password: 'analytical-engine', confirm: 'different' })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0].path).toEqual(['confirm'])
  })

  it('scores password strength', () => {
    expect(passwordStrength('').score).toBe(0)
    expect(passwordStrength('abcdefgh').score).toBe(1)
    expect(passwordStrength('Abcdefgh1234!').score).toBe(4)
  })
})
