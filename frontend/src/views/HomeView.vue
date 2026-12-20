<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import GameCard from '@/components/GameCard.vue'
import TopBar from '@/components/TopBar.vue'
import { useGamesStore } from '@/stores/games'
import { useSessionStore } from '@/stores/session'

const store = useGamesStore()
const session = useSessionStore()
const now = ref(Date.now())
const router = useRouter()
let poll = null

async function switchAccount() {
  await session.logout()
  // The sign-in button then asks Google to show its account chooser.
  router.push({ name: 'login', query: { choose: '1' } })
}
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

    <p v-if="store.signedOut" class="notice notice--error mb-4" role="alert" data-test="signed-out">
      You've been signed out.
      <RouterLink :to="{ name: 'login' }" class="underline hover:text-neon-cyan"
        >Sign in again</RouterLink
      >
    </p>
    <p
      v-else-if="store.error"
      class="notice notice--error mb-4"
      role="alert"
      data-test="list-error"
    >
      Couldn't reach the games server: {{ store.error.replace(/\.$/, '') }}.
      <template v-if="store.games.length">The cards show what it said last.</template>
      It tries again every 15 seconds.
      <button type="button" class="link-btn ml-1 underline" @click="store.refresh()">
        Try now
      </button>
    </p>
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
      <p class="mt-3 text-muted">Signed in with a different Google account than the one Mark has?</p>
      <button
        type="button"
        class="arcade-btn arcade-btn--ghost arcade-btn--sm mt-3"
        data-test="switch-account"
        @click="switchAccount"
      >
        Use another account
      </button>
    </div>
    <div v-else class="grid gap-6 md:grid-cols-2">
      <GameCard
        v-for="g in store.games"
        :key="g.slug"
        :game="g"
        :busy="!!store.busy[g.slug]"
        :result="store.results[g.slug]"
        :me="session.user?.email"
        :now="now"
        @act="(action, hours) => store.act(g.slug, action, hours)"
        @changed="store.refresh()"
      />
    </div>
  </main>
</template>
