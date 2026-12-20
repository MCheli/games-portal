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

  it('brings Mark back to the investigate link after he signs in', async () => {
    sessionStorage.clear()
    const out = makeRouter(null)
    await out.router.push('/investigate?token=abc')
    expect(out.router.currentRoute.value.name).toBe('login')

    const { router } = makeRouter({ email: 'mark@example.com', is_super_admin: true })
    await router.push('/')
    expect(router.currentRoute.value.fullPath).toBe('/investigate?token=abc')
    expect(sessionStorage.getItem('games.afterLogin')).toBeNull()
  })

  it('keeps friends away from the investigate page', async () => {
    sessionStorage.clear()
    const { router } = makeRouter({ email: 'f@example.com', is_super_admin: false })
    await router.push('/investigate?token=abc')
    expect(router.currentRoute.value.name).toBe('home')
  })

  it('names each page in the browser tab', async () => {
    const { router } = makeRouter({ email: 'boss@example.com', is_super_admin: true })
    await router.push('/admin')
    expect(document.title).toBe('Admin · Game servers')
    await router.push('/')
    expect(document.title).toBe('Your games · Game servers')
    await router.push('/privacy')
    expect(document.title).toBe('Privacy policy · Game servers')
  })
})

