<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import ReportDialog from '@/components/ReportDialog.vue'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()
const report = ref(null)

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
      <RouterLink to="/" class="flex shrink-0 items-center gap-2.5" aria-label="Game servers, home">
        <img src="/favicon.svg" alt="" class="h-8 w-8" />
        <span class="neon-title hidden text-xs sm:inline">GAME SERVERS</span>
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
        class="link-btn text-neon-pink"
        :class="session.user?.email ? 'ml-auto sm:ml-0' : 'ml-auto'"
        data-test="report-open"
        @click="report.open()"
      >
        <span class="sm:hidden">Report</span><span class="hidden sm:inline">Report an issue</span>
      </button>
      <button type="button" class="link-btn" @click="logout">Sign out</button>
    </div>
    <ReportDialog ref="report" />
  </header>
</template>
