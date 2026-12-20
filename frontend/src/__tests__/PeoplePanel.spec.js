import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PeoplePanel from '@/components/PeoplePanel.vue'
import GameCard from '@/components/GameCard.vue'
import { api } from '@/api/client'

vi.mock('@/api/client', () => ({
  ApiError: class extends Error {},
  api: { get: vi.fn(async () => null), put: vi.fn(), post: vi.fn() },
}))

const now = Date.parse('2026-12-20T00:00:00Z')
const people = [
  { email: 'christina@example.com', last_login_at: null },
  { email: 'friend@example.com', last_login_at: '2026-12-19T21:00:00Z' },
]

function mountPanel(list = people) {
  return mount(PeoplePanel, {
    props: { slug: 'minecraft', name: 'Minecraft', people: list, now },
    global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
  })
}

async function opened(list) {
  const w = mountPanel(list)
  await w.get('[data-test=people-toggle]').trigger('click')
  return w
}

afterEach(() => vi.clearAllMocks())

describe('PeoplePanel', () => {
  it('shows the count closed, and each person with when they last signed in', async () => {
    const w = mountPanel()
    expect(w.get('[data-test=people-toggle]').text()).toContain('Who can run this (2 people)')
    expect(w.find('[data-test=people-list]').exists()).toBe(false)
    await w.get('[data-test=people-toggle]').trigger('click')
    const rows = w.findAll('[data-test=people-list] li')
    expect(rows[0].text()).toContain('christina@example.com')
    expect(rows[0].text()).toContain("Hasn't signed in yet")
    expect(rows[1].text()).toContain('Last signed in 3h ago')
  })

  it('says when nobody else can run it', async () => {
    const w = await opened([])
    expect(w.get('[data-test=people-empty]').text()).toContain('Only you (the admin)')
    expect(w.get('[data-test=people-toggle]').text()).toContain('(0 people)')
  })

  it('adds an address, then shows their invite message to copy', async () => {
    let resolve
    api.put.mockReturnValue(new Promise((r) => (resolve = r)))
    api.post.mockResolvedValue({
      email: 'jake@example.com',
      games: ['Minecraft'],
      text: 'Hi! I have set you up to run Minecraft.',
    })
    const w = await opened()
    await w.get('[data-test=people-email]').setValue('  Jake@Example.com ')
    await w.get('form').trigger('submit')
    expect(api.put).toHaveBeenCalledWith('/admin/games/minecraft/managers', {
      emails: ['christina@example.com', 'friend@example.com', 'jake@example.com'],
    })
    // Busy while the request runs.
    expect(w.get('[data-test=people-add]').text()).toBe('Adding…')
    expect(w.get('[data-test=people-add]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-test=people-remove]').attributes('disabled')).toBeDefined()
    resolve({ managers: [], added: ['jake@example.com'] })
    await flushPromises()
    expect(w.get('[data-test=people-message]').text()).toBe(
      'Added jake@example.com. Copy the invite message below and send it to them.',
    )
    expect(w.get('[data-test=people-email]').element.value).toBe('')
    expect(w.emitted('changed')).toHaveLength(1)
    expect(api.post).toHaveBeenCalledWith('/admin/invite-message', { email: 'jake@example.com' })
    expect(w.get('[data-test=invite-text]').element.value).toBe(
      'Hi! I have set you up to run Minecraft.',
    )
  })

  it('refuses something that is not one email address, without a request', async () => {
    const w = await opened()
    await w.get('[data-test=people-email]').setValue('jake, christina')
    await w.get('form').trigger('submit')
    expect(api.put).not.toHaveBeenCalled()
    expect(w.get('[data-test=people-message]').text()).toContain('Enter one email address')
  })

  it('shows the server error when a save fails', async () => {
    api.put.mockRejectedValue(new Error('value is not a valid email address'))
    const w = await opened()
    await w.get('[data-test=people-email]').setValue('jake@example.com')
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(w.get('[data-test=people-message]').text()).toBe('value is not a valid email address')
    expect(w.emitted('changed')).toBeUndefined()
  })

  it('asks before removing someone, and removes only them', async () => {
    const confirm = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true)
    api.put.mockResolvedValue({ added: [] })
    const w = await opened()
    await w.findAll('[data-test=people-remove]')[1].trigger('click')
    expect(confirm.mock.calls[0][0]).toContain('Remove friend@example.com from Minecraft?')
    expect(api.put).not.toHaveBeenCalled()
    await w.findAll('[data-test=people-remove]')[1].trigger('click')
    await flushPromises()
    expect(api.put).toHaveBeenCalledWith('/admin/games/minecraft/managers', {
      emails: ['christina@example.com'],
    })
    expect(w.get('[data-test=people-message]').text()).toBe('Removed friend@example.com.')
    confirm.mockRestore()
  })

  it("opens and closes a person's invite message from their row", async () => {
    api.post.mockResolvedValue({ email: 'christina@example.com', games: ['Minecraft'], text: 'Hi!' })
    const w = await opened()
    expect(w.find('[data-test=people-resend]').exists()).toBe(false)
    await w.findAll('[data-test=people-invite]')[0].trigger('click')
    await flushPromises()
    expect(api.post).toHaveBeenCalledWith('/admin/invite-message', {
      email: 'christina@example.com',
    })
    expect(w.findAll('[data-test=invite-message]')).toHaveLength(1)
    await w.findAll('[data-test=people-invite]')[0].trigger('click')
    expect(w.find('[data-test=invite-message]').exists()).toBe(false)
  })
})

describe('GameCard people section', () => {
  const base = {
    slug: 'minecraft',
    display_name: 'Minecraft',
    join: null,
    typical_start_minutes: 3,
    status: 'off',
    desired: { mode: 'off', wants_running: false },
  }
  const stubs = { RouterLink: { template: '<a><slot /></a>' } }

  it('is there for admins (the game has people) and not for managers', () => {
    const admin = mount(GameCard, { props: { game: { ...base, people } }, global: { stubs } })
    expect(admin.find('[data-test=people]').exists()).toBe(true)
    const manager = mount(GameCard, { props: { game: base }, global: { stubs } })
    expect(manager.find('[data-test=people]').exists()).toBe(false)
  })
})
