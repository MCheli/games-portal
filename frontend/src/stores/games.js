import { defineStore } from 'pinia'
import { api } from '@/api/client'

export const useGamesStore = defineStore('games', {
  state: () => ({ games: [], loaded: false, error: '', busy: {} }),
  actions: {
    async refresh() {
      try {
        this.games = await api.get('/games')
        this.error = ''
      } catch (e) {
        this.error = e.message
      } finally {
        this.loaded = true
      }
    },
    async act(slug, action, hours) {
      this.busy = { ...this.busy, [slug]: true }
      try {
        const body = hours == null ? { action } : { action, hours }
        const updated = await api.post(`/games/${encodeURIComponent(slug)}/actions`, body)
        this.games = this.games.map((g) => (g.slug === slug ? updated : g))
        this.error = ''
        // The reconciler scales right after the change; read the Deployment again shortly so
        // the card shows Starting/Stopping without waiting for the next 15-second poll.
        setTimeout(() => this.refresh(), 2500)
      } catch (e) {
        this.error = e.message
      } finally {
        this.busy = { ...this.busy, [slug]: false }
      }
    },
  },
})
