import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import LogPanel from '@/components/LogPanel.vue'
import { api } from '@/api/client'

vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn() },
}))

const body = {
  slug: 'ark',
  phase: { key: 'loading_world', label: 'Loading the world', detail: 'Almost there.' },
  lines: ['Starting the ARK: Survival Ascended dedicated server...', '<b onclick=x>bold?</b>'],
  note: null,
}

afterEach(() => vi.clearAllMocks())

describe('LogPanel', () => {
  it('shows the phase for a running game and emits it to the card', async () => {
    api.get.mockResolvedValue(body)
    const w = mount(LogPanel, { props: { slug: 'ark', name: 'ARK', status: 'starting' } })
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/games/ark/logs')
    expect(w.get('[data-test=phase]').text()).toContain('Loading the world')
    expect(w.emitted('phase')[0]).toEqual([body.phase])
    w.unmount()
  })

  it('does not poll an off game until the log is opened', async () => {
    api.get.mockResolvedValue({ ...body, phase: { key: 'stopped', label: 'Stopped', detail: '' } })
    const w = mount(LogPanel, { props: { slug: 'ark', name: 'ARK', status: 'off' } })
    await flushPromises()
    expect(api.get).not.toHaveBeenCalled()
    await w.get('[data-test=log-toggle]').trigger('click')
    await flushPromises()
    expect(api.get).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('renders log lines as text, never as HTML', async () => {
    api.get.mockResolvedValue(body)
    const w = mount(LogPanel, { props: { slug: 'ark', name: 'ARK', status: 'running' } })
    await w.get('[data-test=log-toggle]').trigger('click')
    await flushPromises()
    const screen = w.get('[data-test=log-lines]')
    expect(screen.find('b').exists()).toBe(false)
    expect(screen.text()).toContain('<b onclick=x>bold?</b>')
    expect(screen.text()).toContain('Starting the ARK')
    w.unmount()
  })
})
