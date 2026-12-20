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
  <main class="mx-auto max-w-5xl px-4 py-6" style="padding-bottom: env(safe-area-inset-bottom)">
    <div class="mb-6 flex flex-wrap items-end justify-between gap-2">
      <h1 class="neon-title caret text-base sm:text-lg">SELECT YOUR GAME</h1>
      <p class="label-pixel">Credits: unlimited</p>
    </div>

    <p v-if="store.error" class="notice notice--error mb-4" role="alert">{{ store.error }}</p>
    <p v-if="!store.loaded" class="pixel blink text-xs text-neon-cyan">LOADING…</p>
    <div
      v-else-if="store.games.length === 0"
      class="panel mx-auto mt-10 max-w-md p-6 text-center"
      data-test="no-access"
    >
      <h2 class="pixel text-sm text-neon-amber">NO GAMES YET</h2>
      <p class="mt-4 text-muted">
        You're signed in as <strong class="text-text">{{ session.user?.email }}</strong
        >, but no game server has been shared with you yet.
      </p>
      <p class="mt-3 text-muted">Ask Mark for access and he'll add this email address.</p>
    </div>
    <div v-else class="grid gap-6 md:grid-cols-2">
      <GameCard
        v-for="g in store.games"
        :key="g.slug"
        :game="g"
        :busy="!!store.busy[g.slug]"
        :now="now"
        @act="(action, hours) => store.act(g.slug, action, hours)"
        @changed="store.refresh()"
      />
    </div>
  </main>
</template>
