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
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

export function installGuards(router) {
  router.beforeEach(async (to) => {
    if (to.meta.open) return true
    const session = useSessionStore()
    if (!session.loaded) await session.load()
    if (to.meta.public) return session.user ? { name: 'home' } : true
    if (!session.user) return { name: 'login' }
    if (to.meta.admin && !session.user.is_super_admin) return { name: 'home' }
    return true
  })
}

const router = createRouter({ history: createWebHistory(import.meta.env.BASE_URL), routes })
installGuards(router)

export default router
