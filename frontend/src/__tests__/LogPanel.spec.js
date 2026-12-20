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

afterEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  document.body.innerHTML = ''
})

async function openLog(lines = body.lines) {
  api.get.mockResolvedValue({ ...body, lines })
  const w = mount(LogPanel, {
    props: { slug: 'ark', name: 'ARK', status: 'running' },
    attachTo: document.body,
  })
  await w.get('[data-test=log-toggle]').trigger('click')
  await flushPromises()
  return w
}

// The live log box (it moves to <body> when full screen).
const box = () => document.querySelector('[data-test=log-box]')
const lineTexts = () =>
  [...document.querySelectorAll('[data-test=log-lines] > div')].map((d) => d.textContent.trim())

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

  it('pause keeps the lines on screen still, and resume shows the newest', async () => {
    const w = await openLog(['one', 'two'])
    expect(w.get('[data-test=log-state]').text()).toBe('LIVE')
    await w.get('[data-test=log-pause]').trigger('click')
    expect(w.get('[data-test=log-state]').text()).toBe('PAUSED')

    // A poll brings a newer tail while paused: the screen doesn't change, a note says so.
    api.get.mockResolvedValue({ ...body, lines: ['two', 'three'] })
    await w.vm.$.setupState.load()
    await flushPromises()
    expect(lineTexts()).toEqual(['one', 'two'])
    expect(w.get('[data-test=log-newer]').text()).toContain('Newer lines are waiting')
    expect(w.get('[data-test=log-pause]').text()).toBe('Show newest')

    await w.get('[data-test=log-pause]').trigger('click')
    expect(lineTexts()).toEqual(['two', 'three'])
    expect(w.get('[data-test=log-state]').text()).toBe('LIVE')
    expect(w.find('[data-test=log-newer]').exists()).toBe(false)
    w.unmount()
  })

  it('scrolling up pauses and scrolling back to the bottom follows again', async () => {
    const w = await openLog(['one', 'two'])
    const el = w.get('[data-test=log-lines]').element
    Object.defineProperty(el, 'scrollHeight', { configurable: true, value: 1000 })
    Object.defineProperty(el, 'clientHeight', { configurable: true, value: 300 })
    el.scrollTop = 200
    await w.get('[data-test=log-lines]').trigger('scroll')
    expect(w.get('[data-test=log-state]').text()).toBe('PAUSED')
    el.scrollTop = 700
    await w.get('[data-test=log-lines]').trigger('scroll')
    expect(w.get('[data-test=log-state]').text()).toBe('LIVE')
    w.unmount()
  })

  it('wrap toggles between wrapped lines and sideways scrolling, and is remembered', async () => {
    const w = await openLog(['a long line'])
    const line = () => w.get('[data-test=log-lines] > div').classes()
    expect(line()).toContain('whitespace-pre-wrap')
    await w.get('[data-test=log-wrap]').trigger('click')
    expect(line()).toContain('whitespace-pre')
    expect(line()).not.toContain('whitespace-pre-wrap')
    expect(w.get('[data-test=log-lines]').classes()).toContain('overflow-auto')
    expect(localStorage.getItem('games.logWrap')).toBe('off')
    w.unmount()
  })

  it('copies the lines on screen and says so', async () => {
    const writeText = vi.fn().mockResolvedValue()
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
    const w = await openLog(['one', 'two'])
    await w.get('[data-test=log-copy]').trigger('click')
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith('one\ntwo')
    expect(w.get('[data-test=log-copy]').text()).toBe('Copied!')

    writeText.mockRejectedValue(new Error('denied'))
    await w.get('[data-test=log-copy]').trigger('click')
    await flushPromises()
    expect(w.get('[data-test=log-copy]').text()).toBe("Couldn't copy")
    w.unmount()
  })

  it('opens full screen as a modal and Escape closes it', async () => {
    const w = await openLog(['one'])
    await w.get('[data-test=log-expand]').trigger('click')
    await flushPromises()
    expect(box().getAttribute('role')).toBe('dialog')
    expect(box().parentElement).toBe(document.body)
    expect(document.body.style.overflow).toBe('hidden')
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(box().getAttribute('role')).toBe(null)
    expect(box().parentElement).not.toBe(document.body)
    expect(document.body.style.overflow).toBe('')
    w.unmount()
  })
})
