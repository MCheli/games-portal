<script setup>
import { computed, nextTick, ref } from 'vue'
import { api } from '@/api/client'
import { useGamesStore } from '@/stores/games'

const MIN = 10
const MAX = 2000

const games = useGamesStore()
const dialog = ref(null)
const text = ref('')
const game = ref('')
const busy = ref(false)
const error = ref('')
const done = ref(null)

const count = computed(() => text.value.trim().length)

async function open() {
  text.value = ''
  game.value = games.games.length === 1 ? games.games[0].slug : ''
  error.value = ''
  done.value = null
  dialog.value?.showModal()
  await nextTick()
  dialog.value?.querySelector('textarea')?.focus()
}

function close() {
  dialog.value?.close()
}

async function submit() {
  if (count.value < MIN || busy.value) return
  busy.value = true
  error.value = ''
  try {
    done.value = await api.post('/reports', {
      text: text.value,
      game_slug: game.value || null,
    })
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

defineExpose({ open })
</script>

<template>
  <dialog
    ref="dialog"
    class="panel m-auto w-[min(32rem,calc(100vw-2rem))] p-0 text-text backdrop:bg-black/70 backdrop:backdrop-blur-sm"
    aria-labelledby="report-title"
    data-test="report-dialog"
  >
    <form class="space-y-4 p-5" @submit.prevent="submit">
      <div class="flex items-start justify-between gap-3">
        <h2 id="report-title" class="neon-title text-sm">REPORT AN ISSUE</h2>
        <button type="button" class="link-btn" aria-label="Close" @click="close">✕</button>
      </div>

      <template v-if="!done">
        <p class="text-sm text-muted">
          Something not working? Tell Mark what happened. He gets an email with your report and
          your email address.
        </p>
        <label class="block label-pixel"
          >Which game
          <select v-model="game" class="field" data-test="report-game">
            <option value="">The website / something else</option>
            <option v-for="g in games.games" :key="g.slug" :value="g.slug">
              {{ g.display_name }}
            </option>
          </select>
        </label>
        <label class="block label-pixel"
          >What happened
          <textarea
            v-model="text"
            rows="6"
            :maxlength="MAX"
            class="field"
            placeholder="e.g. ARK says 'connection timed out' when I join, since about 8 pm."
            data-test="report-text"
          ></textarea>
        </label>
        <p class="flex justify-between text-xs text-muted">
          <span>At least {{ MIN }} characters.</span>
          <span :class="count > MAX - 100 ? 'text-neon-amber' : ''">{{ count }} / {{ MAX }}</span>
        </p>
        <p v-if="error" class="notice notice--error" role="alert">{{ error }}</p>
        <div class="flex justify-end gap-2">
          <button type="button" class="link-btn" @click="close">Cancel</button>
          <button
            type="submit"
            class="arcade-btn arcade-btn--pink"
            :disabled="busy || count < MIN"
            data-test="report-send"
          >
            {{ busy ? 'Sending…' : 'Send report' }}
          </button>
        </div>
      </template>

      <template v-else>
        <p class="notice notice--ok" role="status" data-test="report-done">
          Thanks! Report #{{ done.id }} is saved{{ done.emailed ? ' and Mark has been emailed' : '' }}.
          {{ done.emailed ? '' : "Mark will see it on the portal's admin page." }}
        </p>
        <div class="flex justify-end">
          <button type="button" class="arcade-btn" @click="close">OK</button>
        </div>
      </template>
    </form>
  </dialog>
</template>
