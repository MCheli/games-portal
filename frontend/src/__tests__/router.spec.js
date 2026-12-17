import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { installGuards, routes } from '@/router'
import { useSessionStore } from '@/stores/session'

function makeRouter(user) {
  setActivePinia(createPinia())
  const session = useSessionStore()
  session.load = vi.fn(async () => {
    session.user = user
    session.loaded = true
  })
  const router = createRouter({ history: createMemoryHistory(), routes })
  installGuards(router)
  return { router, session }
}

describe('router', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('shows the privacy policy to a signed-out visitor without a session check', async () => {
    const { router, session } = makeRouter(null)
    await router.push('/privacy')
    expect(router.currentRoute.value.name).toBe('privacy')
    expect(session.load).not.toHaveBeenCalled()
  })

  it('shows the privacy policy to a signed-in user too', async () => {
    const { router } = makeRouter({ email: 'a@example.com', is_super_admin: false })
    await router.push('/privacy')
    expect(router.currentRoute.value.name).toBe('privacy')
  })

  it('still sends a signed-out visitor from the games to the sign-in page', async () => {
    const { router } = makeRouter(null)
    await router.push('/')
    expect(router.currentRoute.value.name).toBe('login')
  })
})
