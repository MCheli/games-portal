<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import GameCard from '@/components/GameCard.vue'
import TopBar from '@/components/TopBar.vue'
import { useGamesStore } from '@/stores/games'
import { useSessionStore } from '@/stores/session'

const store = useGamesStore()
const session = useSessionStore()
const now = ref(Date.now())
let poll = null
let tick = null

function onVisible() {
  if (document.visibilityState === 'visible') store.refresh()
}

onMounted(() => {
  store.refresh()
  poll = setInterval(() => document.visibilityState === 'visible' && store.refresh(), 15000)
  tick = setInterval(() => (now.value = Date.now()), 30000)
  document.addEventListener('visibilitychange', onVisible)
})
onUnmounted(() => {
  clearInterval(poll)
  clearInterval(tick)
  document.removeEventListener('visibilitychange', onVisible)
})
</script>

<template>
  <TopBar />
  <main class="mx-auto max-w-3xl px-4 py-5" style="padding-bottom: env(safe-area-inset-bottom)">
    <p v-if="store.error" class="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
      {{ store.error }}
    </p>
    <p v-if="!store.loaded" class="text-slate-500">Loading…</p>
    <div
      v-else-if="store.games.length === 0"
      class="mx-auto mt-10 max-w-sm rounded-2xl bg-white p-6 text-center shadow-sm ring-1 ring-slate-200"
      data-test="no-access"
    >
      <h1 class="text-xl font-semibold">No games yet</h1>
      <p class="mt-2 text-slate-600">
        You're signed in as <strong>{{ session.user?.email }}</strong
        >, but no game server has been shared with you yet.
      </p>
      <p class="mt-3 text-slate-600">Ask Mark for access and he'll add this email address.</p>
    </div>
    <div v-else class="grid gap-4 sm:grid-cols-2">
      <GameCard
        v-for="g in store.games"
        :key="g.slug"
        :game="g"
        :busy="!!store.busy[g.slug]"
        :now="now"
        @act="(action, hours) => store.act(g.slug, action, hours)"
      />
    </div>
  </main>
</template>
