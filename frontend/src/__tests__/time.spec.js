import { describe, expect, it } from 'vitest'
import { describePlan, formatDuration } from '@/lib/time'

describe('formatDuration', () => {
  it('formats days, hours and minutes', () => {
    expect(formatDuration(30)).toBe('under a minute')
    expect(formatDuration(14 * 60)).toBe('14m')
    expect(formatDuration(5 * 3600 + 12 * 60)).toBe('5h 12m')
    expect(formatDuration(6 * 3600)).toBe('6h')
    expect(formatDuration(2 * 86400 + 3 * 3600)).toBe('2d 3h')
    expect(formatDuration(3 * 86400)).toBe('3d')
  })
})

describe('describePlan', () => {
  const now = Date.parse('2026-12-16T20:00:00Z')
  it('says off, always on, or the time left', () => {
    expect(describePlan({ mode: 'off' }, now)).toBe('Off')
    expect(describePlan({ mode: 'always_on' }, now)).toBe('Always on')
    expect(describePlan({ mode: 'on_until', until: '2026-12-17T02:00:00Z' }, now)).toBe('6h left')
    expect(describePlan({ mode: 'on_until', until: '2026-12-16T19:00:00Z' }, now)).toBe(
      'Turning off',
    )
  })
})
