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
  <header class="bg-slate-900 text-white" style="padding-top: env(safe-area-inset-top)">
    <div class="mx-auto flex max-w-3xl items-center gap-3 px-4 py-3">
      <RouterLink to="/" class="text-lg font-bold">Game servers</RouterLink>
      <RouterLink
        v-if="session.user?.is_super_admin"
        to="/admin"
        class="rounded-md px-2 py-1 text-sm text-slate-300 hover:bg-slate-800 hover:text-white"
        active-class="bg-slate-800 text-white"
      >
        Admin
      </RouterLink>
      <span class="ml-auto hidden truncate text-sm text-slate-400 sm:inline">{{
        session.user?.email
      }}</span>
      <button
        type="button"
        class="rounded-md px-2 py-1 text-sm text-slate-300 hover:bg-slate-800 hover:text-white"
        :class="session.user?.email ? '' : 'ml-auto'"
        @click="logout"
      >
        Sign out
      </button>
    </div>
  </header>
</template>
