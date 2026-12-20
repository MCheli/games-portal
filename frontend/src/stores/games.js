import { defineStore } from 'pinia'
import { api } from '@/api/client'
import { formatDuration } from '@/lib/time'

/** What a button did, in plain words, for the note on the card. */
export function actionDone(action, hours, game) {
  const span = hours == null ? '' : formatDuration(hours * 3600)
  const ready =
    game?.status === 'running'
      ? ''
      : ` Usually ready in about ${game?.typical_start_minutes} minutes.`
  return (
    {
      on_for: `Turning on for ${span}.${ready}`,
      extend: `Added ${span}.`,
      always_on: `Set to always on.${ready}`,
      off_after: `It will turn off in ${span}.`,
      off_now: 'Turning off. It saves the world first, which can take a minute or two.',
    }[action] ?? 'Done.'
  )
}

const RESULT_MS = 15000
const resultTimers = {}

export const useGamesStore = defineStore('games', {
  // error: the list couldn't be read (shown above the cards). results: what the last button on
  // each card did, or why it failed (shown on that card).
  state: () => ({
    games: [],
    loaded: false,
    error: '',
    signedOut: false,
    busy: {},
    results: {},
  }),
  actions: {
    // A success note goes away after a while (the card shows the new state anyway); an error
    // stays until the next button press.
    setResult(slug, result) {
      clearTimeout(resultTimers[slug])
      this.results = { ...this.results, [slug]: result }
      if (result?.ok) {
        resultTimers[slug] = setTimeout(() => {
          this.results = { ...this.results, [slug]: null }
        }, RESULT_MS)
      }
    },
    async refresh() {
      try {
        this.games = await api.get('/games')
        this.error = ''
        this.signedOut = false
      } catch (e) {
        this.error = e.message
        // 401: the session ended (signed out elsewhere, or it expired).
        this.signedOut = e.status === 401
      } finally {
        this.loaded = true
      }
    },
    async act(slug, action, hours) {
      this.busy = { ...this.busy, [slug]: true }
      this.setResult(slug, null)
      try {
        const body = hours == null ? { action } : { action, hours }
        const updated = await api.post(`/games/${encodeURIComponent(slug)}/actions`, body)
        this.games = this.games.map((g) => (g.slug === slug ? updated : g))
        this.setResult(slug, { ok: true, text: actionDone(action, hours, updated) })
        // The reconciler scales right after the change; read the Deployment again shortly so
        // the card shows Starting/Stopping without waiting for the next 15-second poll.
        setTimeout(() => this.refresh(), 2500)
      } catch (e) {
        this.setResult(slug, { ok: false, text: `That didn't work: ${e.message}` })
      } finally {
        this.busy = { ...this.busy, [slug]: false }
      }
    },
  },
})
