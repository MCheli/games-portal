import { describe, expect, it } from 'vitest'
import { describePlan, formatAgo, formatDuration, formatEastern, formatUntil } from '@/lib/time'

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

describe('formatAgo and formatEastern', () => {
  const now = Date.parse('2026-12-20T00:00:00Z')
  it('says how long ago, or how long until', () => {
    expect(formatAgo('2026-12-19T23:59:30Z', now)).toBe('just now')
    expect(formatAgo('2026-12-19T23:48:00Z', now)).toBe('12m ago')
    expect(formatAgo('2026-12-19T21:00:00Z', now)).toBe('3h ago')
    expect(formatAgo('2026-12-17T00:00:00Z', now)).toBe('3d ago')
    expect(formatAgo('2026-12-20T00:05:00Z', now)).toBe('in 5m')
    expect(formatAgo(null, now)).toBe('')
  })
  it('shows clock times in Eastern, whatever the browser time zone', () => {
    expect(formatEastern('2026-12-20T00:01:00Z')).toBe('Dec 19, 7:01 PM EST')
    expect(formatEastern('2026-07-04T16:30:00Z')).toBe('Jul 4, 12:30 PM EDT')
  })
})

describe('formatUntil', () => {
  const now = Date.parse('2026-12-16T20:00:00Z')
  it('gives a weekday this week and a date further out, in Eastern time', () => {
    expect(formatUntil('2026-12-17T02:00:00Z', now)).toBe('Wed, 9:00 PM EST')
    expect(formatUntil('2026-12-28T02:00:00Z', now)).toBe('Dec 27, 9:00 PM EST')
  })
})
