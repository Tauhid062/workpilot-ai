/** Helpers for calendar dates ("YYYY-MM-DD") that must not shift with time zones. */

export function parseDay(value: string): Date {
  const [y, m, d] = value.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toDay(date: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`
}

export function today(): string {
  return toDay(new Date())
}

export function addDays(date: Date, days: number): Date {
  const d = new Date(date)
  d.setDate(d.getDate() + days)
  return d
}

export function diffDays(a: Date, b: Date): number {
  return Math.round((a.getTime() - b.getTime()) / 86_400_000)
}

export function startOfWeek(date: Date): Date {
  const d = new Date(date.getFullYear(), date.getMonth(), date.getDate())
  const day = (d.getDay() + 6) % 7 // Monday = 0
  return addDays(d, -day)
}

export function formatDay(value: string | null | undefined, opts: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric' }) {
  if (!value) return ''
  return new Intl.DateTimeFormat(undefined, opts).format(parseDay(value))
}

/** "Today", "Tomorrow", "in 3 days", "2 days ago" for a due date. */
export function relativeDay(value: string): string {
  const n = diffDays(parseDay(value), parseDay(today()))
  if (n === 0) return 'Today'
  if (n === 1) return 'Tomorrow'
  if (n === -1) return 'Yesterday'
  return new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' }).format(n, 'day')
}

/** The 6×7 grid of days shown for a month, starting on Monday. */
export function monthGrid(year: number, month: number): Date[] {
  const first = startOfWeek(new Date(year, month, 1))
  return Array.from({ length: 42 }, (_, i) => addDays(first, i))
}
