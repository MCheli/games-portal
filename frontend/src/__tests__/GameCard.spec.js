import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import GameCard from '@/components/GameCard.vue'

const logs = vi.hoisted(() => ({ body: null }))
vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn(async () => logs.body) },
}))

const now = Date.parse('2026-12-16T20:00:00Z')

function game(desired, status = 'off') {
  return {
    slug: 'minecraft',
    display_name: 'Minecraft',
    connect_info: 'minecraft.markcheli.com:25565',
    join: {
      address: 'minecraft.markcheli.com:25565',
      host: 'minecraft.markcheli.com',
      port: '25565',
      steps: ['Multiplayer, then Add Server.', 'Server Address: minecraft.markcheli.com'],
    },
    typical_start_minutes: 3,
    status,
    desired: { until: null, seconds_left: null, ...desired },
  }
}

describe('GameCard', () => {
  it('offers to turn an off game on', async () => {
    const w = mount(GameCard, { props: { game: game({ mode: 'off', wants_running: false }), now } })
    expect(w.get('[data-test=status]').text()).toBe('Off')
    expect(w.get('[data-test=connect]').text()).toBe('minecraft.markcheli.com:25565')
    expect(w.find('[data-test=off-now]').exists()).toBe(false)
    await w.get('[data-test=on_for-6]').trigger('click')
    await w.get('[data-test=on_for-72]').trigger('click')
    await w.get('[data-test=always-on]').trigger('click')
    expect(w.emitted('act')).toEqual([['on_for', 6], ['on_for', 72], ['always_on']])
  })

  it('shows time left and offers to extend a running window', async () => {
    const desired = { mode: 'on_until', until: '2026-12-17T02:00:00Z', wants_running: true }
    const w = mount(GameCard, { props: { game: game(desired, 'running'), now } })
    expect(w.get('[data-test=status]').text()).toBe('Running')
    expect(w.get('[data-test=plan]').text()).toContain('6h left')
    await w.get('[data-test=extend-24]').trigger('click')
    expect(w.emitted('act')).toEqual([['extend', 24]])
  })

  it('offers turn-off-after for an always-on game', async () => {
    const desired = { mode: 'always_on', wants_running: true }
    const w = mount(GameCard, { props: { game: game(desired, 'starting'), now } })
    expect(w.get('[data-test=plan]').text()).toContain('Always on')
    expect(w.text()).toContain('Usually ready in about 3 minutes')
    expect(w.find('[data-test=always-on]').exists()).toBe(false)
    await w.get('[data-test=off_after-6]').trigger('click')
    expect(w.emitted('act')).toEqual([['off_after', 6]])
  })

  it('plays the power-on effect when an off game is turned on', async () => {
    const w = mount(GameCard, { props: { game: game({ mode: 'off', wants_running: false }), now } })
    expect(w.get('article').classes()).toContain('is-off')
    await w.get('[data-test=on_for-6]').trigger('click')
    await new Promise((r) => requestAnimationFrame(r))
    await w.vm.$nextTick()
    expect(w.get('article').classes()).toContain('power-on')
  })

  it('powers on when the server reports starting after being off', async () => {
    const w = mount(GameCard, { props: { game: game({ mode: 'off', wants_running: false }), now } })
    await w.setProps({ game: game({ mode: 'always_on', wants_running: true }, 'starting') })
    await new Promise((r) => requestAnimationFrame(r))
    await w.vm.$nextTick()
    expect(w.get('article').classes()).toEqual(expect.arrayContaining(['is-starting', 'power-on']))
  })

  it('shows how to join, with the steps in order and a copy button', async () => {
    const writeText = vi.fn().mockResolvedValue()
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    const w = mount(GameCard, { props: { game: game({ mode: 'off', wants_running: false }), now } })
    expect(w.get('[data-test=join-port]').text()).toBe('Port 25565')
    expect(w.findAll('[data-test=join-steps] li').map((li) => li.text())).toEqual([
      '1.Multiplayer, then Add Server.',
      '2.Server Address: minecraft.markcheli.com',
    ])
    await w.get('[data-test=copy-address]').trigger('click')
    expect(writeText).toHaveBeenCalledWith('minecraft.markcheli.com:25565')
  })

  it('escapes join text instead of rendering it as HTML', () => {
    const g = game({ mode: 'off', wants_running: false })
    g.join = { ...g.join, steps: ['<img src=x onerror=alert(1)>'] }
    const w = mount(GameCard, { props: { game: g, now } })
    expect(w.find('[data-test=join-steps] img').exists()).toBe(false)
    expect(w.get('[data-test=join-steps]').text()).toContain('<img src=x onerror=alert(1)>')
  })

  it('has no join panel when the API sends none', () => {
    const g = { ...game({ mode: 'off', wants_running: false }), join: null }
    const w = mount(GameCard, { props: { game: g, now } })
    expect(w.find('[data-test=join]').exists()).toBe(false)
  })

  it('says how long a start has been going, and when it is slow', async () => {
    const desired = { mode: 'always_on', wants_running: true }
    const g = { ...game(desired, 'starting'), started_at: '2026-12-16T19:58:00Z' }
    const w = mount(GameCard, { props: { game: g, now } })
    expect(w.get('[data-test=start-progress]').text()).toContain('Started 2 min ago')
    expect(w.find('[data-test=slow-start]').exists()).toBe(false)
    await w.setProps({ game: { ...g, started_at: '2026-12-16T19:40:00Z' } })
    expect(w.get('[data-test=slow-start]').text()).toContain('Taking longer than usual')
  })

  it('says who changed the plan last and how long ago', async () => {
    const desired = {
      mode: 'on_until',
      until: '2026-12-17T02:00:00Z',
      wants_running: true,
      set_by: null,
      set_by_name: 'Jake',
      set_at: '2026-12-16T19:00:00Z',
    }
    // A manager's browser gets only the first name.
    const w = mount(GameCard, { props: { game: game(desired, 'running'), now } })
    const line = () => w.get('[data-test=last-change]')
    expect(line().text()).toBe('Timer set by Jake · 1h ago')
    expect(line().attributes('title')).not.toContain('@')
    // An admin's browser also gets the address: the line still shows the name, hover the address.
    await w.setProps({ game: game({ ...desired, set_by: 'jake@example.com' }, 'running') })
    expect(line().text()).toBe('Timer set by Jake · 1h ago')
    expect(line().attributes('title')).toContain('jake@example.com')
    await w.setProps({ me: 'Jake@Example.com' })
    expect(line().text()).toBe('Timer set by you · 1h ago')
    const off = {
      mode: 'off',
      wants_running: false,
      set_by: 'system',
      set_by_name: 'system',
      set_at: desired.set_at,
    }
    await w.setProps({ game: game(off) })
    expect(w.get('[data-test=last-change]').text()).toContain('Turned off automatically')
  })

  it('shows the end time in Eastern time', () => {
    const desired = { mode: 'on_until', until: '2026-12-17T02:00:00Z', wants_running: true }
    const w = mount(GameCard, { props: { game: game(desired, 'running'), now } })
    expect(w.get('[data-test=plan]').text()).toContain('off at Wed, 9:00 PM EST')
  })

  it('labels the custom hours field and explains a bad number instead of ignoring it', async () => {
    const w = mount(GameCard, { props: { game: game({ mode: 'off', wants_running: false }), now } })
    await w.get('button.arcade-btn--ghost').trigger('click')
    const form = w.get('[data-test=custom-form]')
    expect(form.get('label').text()).toBe('Turn on for')
    await form.get('input').setValue('0')
    await form.trigger('submit')
    expect(w.get('[data-test=custom-error]').text()).toContain('from 0.25')
    expect(w.emitted('act')).toBeUndefined()
    await form.get('input').setValue('2.5')
    await form.trigger('submit')
    expect(w.emitted('act')).toEqual([['on_for', 2.5]])
    expect(w.find('[data-test=custom-form]').exists()).toBe(false)
  })

  it('shows that a button is working, then what it did, on the card itself', async () => {
    const g = game({ mode: 'off', wants_running: false })
    const w = mount(GameCard, { props: { game: g, now, busy: true } })
    expect(w.get('[data-test=act-busy]').text()).toBe('Sending…')
    await w.setProps({ busy: false, result: { ok: false, text: "That didn't work: nope" } })
    const note = w.get('[data-test=act-result]')
    expect(note.text()).toBe("That didn't work: nope")
    expect(note.attributes('role')).toBe('alert')
  })
})

