import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import GameCard from '@/components/GameCard.vue'

const now = Date.parse('2026-12-16T20:00:00Z')

function game(desired, status = 'off') {
  return {
    slug: 'minecraft',
    display_name: 'Minecraft',
    connect_info: 'minecraft.markcheli.com:25565',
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
})
