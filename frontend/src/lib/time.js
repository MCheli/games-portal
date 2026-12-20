// Time formatting for the game cards.

/** "2d 3h", "5h 12m", "14m", "under a minute" for a number of seconds. */
export function formatDuration(seconds) {
  if (seconds == null) return ''
  const s = Math.max(0, Math.floor(seconds))
  if (s < 60) return 'under a minute'
  const days = Math.floor(s / 86400)
  const hours = Math.floor((s % 86400) / 3600)
  const minutes = Math.floor((s % 3600) / 60)
  if (days > 0) return hours ? `${days}d ${hours}h` : `${days}d`
  if (hours > 0) return minutes ? `${hours}h ${minutes}m` : `${hours}h`
  return `${minutes}m`
}

/** What the card says about the plan: "Always on", "Off", "5h 12m left". */
export function describePlan(desired, now = Date.now()) {
  if (!desired || desired.mode === 'off') return 'Off'
  if (desired.mode === 'always_on') return 'Always on'
  if (desired.mode === 'on_until' && desired.until) {
    const left = (new Date(desired.until).getTime() - now) / 1000
    if (left <= 0) return 'Turning off'
    return `${formatDuration(left)} left`
  }
  return desired.mode
}

/** "Wed 10:30 PM" for the end of a window, in the viewer's time zone. */
export function formatUntil(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString(undefined, {
    weekday: 'short',
    hour: 'numeric',
    minute: '2-digit',
  })
}

export const STATUS_LABELS = {
  off: 'Off',
  starting: 'Starting',
  running: 'Running',
  stopping: 'Stopping',
  unknown: 'Unknown',
}

// Mark's site runs on Eastern time; every clock time on it says so.
export const SITE_TZ = 'America/New_York'

/** "3h ago", "2d ago", "just now", or "in 5m" for a time in the future. */
export function formatAgo(iso, now = Date.now()) {
  if (!iso) return ''
  const diff = (now - new Date(iso).getTime()) / 1000
  if (Math.abs(diff) < 60) return 'just now'
  const s = Math.abs(diff)
  const days = Math.floor(s / 86400)
  const hours = Math.floor(s / 3600)
  const minutes = Math.floor(s / 60)
  const span = days >= 1 ? `${days}d` : hours >= 1 ? `${hours}h` : `${minutes}m`
  return diff > 0 ? `${span} ago` : `in ${span}`
}

/** "Dec 19, 7:01 PM EST" in Eastern time. */
export function formatEastern(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('en-US', {
    timeZone: SITE_TZ,
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
}
