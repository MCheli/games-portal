import { defineStore } from 'pinia'
import { api, ApiError } from '@/api/client'

export const useSessionStore = defineStore('session', {
  state: () => ({ user: null, loaded: false, googleConfigured: true }),
  actions: {
    async load() {
      try {
        this.user = await api.get('/me')
      } catch (e) {
        // Signed out (401), or the server is unreachable: show the sign-in page either way.
        if (!(e instanceof ApiError)) console.warn('session check failed', e)
        this.user = null
        const cfg = await api.get('/auth/config').catch(() => null)
        this.googleConfigured = cfg?.google_configured ?? true
      } finally {
        this.loaded = true
      }
    },
    async logout() {
      await api.post('/auth/logout').catch(() => null)
      this.user = null
    },
  },
})
