import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import AdminView from '@/views/AdminView.vue'
import { api } from '@/api/client'

vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn() },
}))

const game = {
  slug: 'minecraft',
  display_name: 'Minecraft',
  namespace: 'minecraft',
  deployment: 'minecraft',
  connect_info: '',
  join_steps: '',
  typical_start_minutes: 3,
  managers: ['friend@example.com'],
}

function mountView() {
  setActivePinia(createPinia())
  api.get.mockImplementation((path) => Promise.resolve(path === '/admin/games' ? [game] : []))
  return mount(AdminView, { global: { stubs: { TopBar: true } } })
}

afterEach(() => vi.clearAllMocks())

const invite = (email) => ({
  email,
  games: ['Minecraft'],
  text: `Hi! I've set you up to run Minecraft on my game servers.\n\nusing this exact address: ${email}\n`,
})

describe('AdminView invite messages', () => {
  it('shows a copyable invite message for each address a save added, and sends nothing', async () => {
    api.patch.mockResolvedValue(game)
    api.put.mockResolvedValue({ ...game, added: ['pal@example.com'] })
    api.post.mockImplementation((path, body) => Promise.resolve(invite(body.email)))
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[data-test="admin-saved"]').text()).toContain('Saved Minecraft.')
    expect(wrapper.find('[data-test="admin-saved"]').text()).toContain('Copy each new person')
    expect(api.post).toHaveBeenCalledTimes(1)
    expect(api.post).toHaveBeenCalledWith('/admin/invite-message', { email: 'pal@example.com' })
    const boxes = wrapper.findAll('[data-test="invite-message"]')
    expect(boxes).toHaveLength(1)
    expect(boxes[0].get('[data-test="invite-text"]').element.value).toContain(
      'using this exact address: pal@example.com',
    )
  })

  it('a save that adds nobody shows no invite message', async () => {
    api.patch.mockResolvedValue(game)
    api.put.mockResolvedValue({ ...game, added: [] })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[data-test="admin-saved"]').text()).toBe('Saved Minecraft.')
    expect(wrapper.find('[data-test="invite-message"]').exists()).toBe(false)
    expect(api.post).not.toHaveBeenCalled()
  })

  it("opens a manager's invite message from their row, with Copy", async () => {
    api.post.mockResolvedValue(invite('friend@example.com'))
    const writeText = vi.fn().mockResolvedValue()
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
    const wrapper = mountView()
    await flushPromises()
    expect(wrapper.find('[data-test="resend-invite"]').exists()).toBe(false)
    await wrapper.find('[data-test="invite-open"]').trigger('click')
    await flushPromises()
    expect(api.post).toHaveBeenCalledWith('/admin/invite-message', {
      email: 'friend@example.com',
    })
    await wrapper.find('[data-test="invite-copy"]').trigger('click')
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith(invite('friend@example.com').text)
    expect(wrapper.find('[data-test="invite-copy"]').text()).toBe('Copied!')
  })
})
