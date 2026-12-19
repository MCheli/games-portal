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

describe('AdminView invites', () => {
  it('says the save worked and why an invite could not be sent', async () => {
    api.patch.mockResolvedValue(game)
    api.put.mockResolvedValue({
      ...game,
      invites: [
        { email: 'pal@example.com', status: 'sent', detail: 'via cloudflare' },
        { email: 'new@example.com', status: 'failed', detail: 'Cloudflare answered HTTP 403' },
      ],
    })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[data-test="admin-saved"]').text()).toBe(
      'Saved Minecraft. Invite emailed to pal@example.com.',
    )
    expect(wrapper.find('[data-test="invite-problem"]').text()).toBe(
      "Invite email to new@example.com couldn't be sent: Cloudflare answered HTTP 403",
    )
  })

  it('resends one manager their invite', async () => {
    api.post.mockResolvedValue({ email: 'friend@example.com', status: 'sent', detail: 'via smtp' })
    const wrapper = mountView()
    await flushPromises()
    await wrapper.find('[data-test="resend-invite"]').trigger('click')
    await flushPromises()
    expect(api.post).toHaveBeenCalledWith('/admin/games/minecraft/managers/invite', {
      email: 'friend@example.com',
    })
    expect(wrapper.find('[data-test="admin-saved"]').text()).toBe(
      'Resent the Minecraft invite. Invite emailed to friend@example.com.',
    )
  })
})
