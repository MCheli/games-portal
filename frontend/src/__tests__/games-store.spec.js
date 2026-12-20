import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { actionDone, useGamesStore } from '@/stores/games'
import { api } from '@/api/client'

vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn(async () => []), post: vi.fn() },
}))

const mc = { slug: 'minecraft', status: 'off', typical_start_minutes: 3 }

beforeEach(() => {
  setActivePinia(createPinia())
  vi.useFakeTimers()
})
afterEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})

describe('games store buttons', () => {
  it('puts what a button did on that game, and clears it after a while', async () => {
    const store = useGamesStore()
    store.games = [mc]
    api.post.mockResolvedValue({ ...mc, status: 'off' })
    const pending = store.act('minecraft', 'on_for', 6)
    expect(store.busy.minecraft).toBe(true)
    await pending
    expect(store.busy.minecraft).toBe(false)
    expect(store.results.minecraft).toEqual({
      ok: true,
      text: 'Turning on for 6h. Usually ready in about 3 minutes.',
    })
    expect(store.error).toBe('')
    vi.advanceTimersByTime(15000)
    expect(store.results.minecraft).toBe(null)
  })

  it('keeps a failure on the card, not at the top of the page', async () => {
    const store = useGamesStore()
    store.games = [mc]
    api.post.mockRejectedValue(new Error('It is off'))
    await store.act('minecraft', 'extend', 6)
    expect(store.results.minecraft).toEqual({ ok: false, text: "That didn't work: It is off" })
    expect(store.error).toBe('')
    vi.advanceTimersByTime(60000)
    expect(store.results.minecraft.ok).toBe(false)
  })

  it('words each action plainly', () => {
    const running = { ...mc, status: 'running' }
    expect(actionDone('extend', 24, running)).toBe('Added 1d.')
    expect(actionDone('always_on', undefined, running)).toBe('Set to always on.')
    expect(actionDone('off_after', 1.5, running)).toBe('It will turn off in 1h 30m.')
    expect(actionDone('off_now', undefined, running)).toContain('Turning off.')
  })
})

describe('games store refresh', () => {
  it('tells a lapsed session apart from a server problem', async () => {
    const store = useGamesStore()
    api.get.mockRejectedValueOnce(Object.assign(new Error('Not signed in'), { status: 401 }))
    await store.refresh()
    expect(store.signedOut).toBe(true)
    api.get.mockRejectedValueOnce(Object.assign(new Error('Request failed (502)'), { status: 502 }))
    await store.refresh()
    expect(store.signedOut).toBe(false)
    expect(store.error).toBe('Request failed (502)')
    api.get.mockResolvedValueOnce([])
    await store.refresh()
    expect(store.error).toBe('')
  })
})
