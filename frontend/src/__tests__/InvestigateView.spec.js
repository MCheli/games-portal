import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import InvestigateView from '@/views/InvestigateView.vue'
import { api } from '@/api/client'

vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn(), post: vi.fn() },
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: { token: 'tok en' } }),
  useRouter: () => ({ push: vi.fn() }),
  RouterLink: { template: '<a><slot /></a>' },
}))

const report = {
  id: 7,
  created_at: '2026-12-17T12:00:00Z',
  reporter_email: 'friend@example.com',
  text: '<img src=x onerror=alert(1)> it broke',
  dispatch_status: null,
  investigated_at: null,
}
const page = {
  report,
  game_name: 'Minecraft',
  used: false,
  csrf: 'c5rf',
  dispatch_configured: false,
  brief: 'LOOK-ONLY brief',
}

afterEach(() => vi.clearAllMocks())

function mountView() {
  setActivePinia(createPinia())
  return mount(InvestigateView, { global: { stubs: { TopBar: true } } })
}

describe('InvestigateView', () => {
  it('only reads on open, and shows the report as text', async () => {
    api.get.mockResolvedValue(page)
    const w = mountView()
    await flushPromises()
    expect(api.get).toHaveBeenCalledWith('/reports/investigate?token=tok%20en')
    expect(api.post).not.toHaveBeenCalled()
    const text = w.get('[data-test=investigate-text]')
    expect(text.find('img').exists()).toBe(false)
    expect(text.text()).toContain('<img src=x onerror=alert(1)> it broke')
  })

  it('posts the token and CSRF token only when Mark confirms', async () => {
    api.get.mockResolvedValue(page)
    api.post.mockResolvedValue({
      dispatch_status: 'not_configured',
      detail: 'not connected',
      brief: 'LOOK-ONLY brief',
      report: { ...report, dispatch_status: 'not_configured', dispatch_detail: 'not connected' },
    })
    const w = mountView()
    await flushPromises()
    await w.get('[data-test=investigate-confirm]').trigger('click')
    await flushPromises()
    expect(api.post).toHaveBeenCalledWith('/reports/7/investigate', {
      token: 'tok en',
      csrf: 'c5rf',
    })
    expect(w.find('[data-test=investigate-confirm]').exists()).toBe(false)
    expect(w.get('[data-test=investigate-used]').text()).toContain('not connected')
    expect(w.get('[data-test=investigate-brief]').text()).toContain('LOOK-ONLY brief')
  })

  it('shows the server error for a bad or used link', async () => {
    api.get.mockRejectedValue(new Error('This link has expired.'))
    const w = mountView()
    await flushPromises()
    expect(w.get('[data-test=investigate-error]').text()).toBe('This link has expired.')
  })
})
