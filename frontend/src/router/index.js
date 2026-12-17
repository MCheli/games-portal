import { createRouter, createWebHistory } from 'vue-router'
import { useSessionStore } from '@/stores/session'

export const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true },
  },
  {
    // Open to everyone, signed in or not (Google's consent screen links here).
    path: '/privacy',
    name: 'privacy',
    component: () => import('@/views/PrivacyView.vue'),
    meta: { open: true },
  },
  { path: '/', name: 'home', component: () => import('@/views/HomeView.vue') },
  {
    path: '/admin',
    name: 'admin',
    component: () => import('@/views/AdminView.vue'),
    meta: { admin: true },
  },
  {
    // The "Investigate with an agent" button in a report email (super admins only).
    path: '/investigate',
    name: 'investigate',
    component: () => import('@/views/InvestigateView.vue'),
    meta: { admin: true },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

// Where a signed-out visitor was going (e.g. the investigate link from an email), so sign-in
// can bring them back. Only in-app paths are kept.
const RETURN_KEY = 'games.afterLogin'

function rememberReturn(path) {
  try {
    if (path.startsWith('/') && !path.startsWith('//')) sessionStorage.setItem(RETURN_KEY, path)
  } catch {
    /* storage blocked: they land on the home page instead */
  }
}

function takeReturn() {
  try {
    const path = sessionStorage.getItem(RETURN_KEY)
    sessionStorage.removeItem(RETURN_KEY)
    return path && path.startsWith('/') && !path.startsWith('//') ? path : null
  } catch {
    return null
  }
}

export function installGuards(router) {
  router.beforeEach(async (to) => {
    if (to.meta.open) return true
    const session = useSessionStore()
    if (!session.loaded) await session.load()
    if (to.meta.public) return session.user ? { name: 'home' } : true
    if (!session.user) {
      if (to.name !== 'home') rememberReturn(to.fullPath)
      return { name: 'login' }
    }
    if (to.name === 'home') {
      const back = takeReturn()
      if (back && back !== '/') return back
    }
    if (to.meta.admin && !session.user.is_super_admin) return { name: 'home' }
    return true
  })
}

const router = createRouter({ history: createWebHistory(import.meta.env.BASE_URL), routes })
installGuards(router)

export default router
