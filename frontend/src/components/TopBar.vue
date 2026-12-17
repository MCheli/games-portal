<script setup>
import { useRouter } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()

async function logout() {
  await session.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <header
    class="sticky top-0 z-40 border-b-2 border-neon-pink/40 bg-ink/85 backdrop-blur"
    style="padding-top: env(safe-area-inset-top)"
  >
    <div class="mx-auto flex max-w-5xl items-center gap-2 px-4 py-3">
      <RouterLink to="/" class="flex items-center gap-2.5" aria-label="Game servers, home">
        <img src="/favicon.svg" alt="" class="h-8 w-8" />
        <span class="neon-title text-[0.7rem] sm:text-xs">GAME SERVERS</span>
      </RouterLink>
      <RouterLink
        v-if="session.user?.is_super_admin"
        to="/admin"
        class="link-btn ml-1"
        active-class="is-active"
      >
        Admin
      </RouterLink>
      <span
        class="crt ml-auto hidden truncate text-lg text-neon-lime sm:inline"
        :title="session.user?.email"
        >1P {{ session.user?.email }}</span
      >
      <button
        type="button"
        class="link-btn"
        :class="session.user?.email ? 'sm:ml-0 ml-auto' : 'ml-auto'"
        @click="logout"
      >
        Sign out
      </button>
    </div>
  </header>
</template>
