<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const route = useRoute()
const session = useSessionStore()
const ERRORS = {
  google: 'Google sign-in did not finish. Please try again.',
  unverified: 'That Google account has no verified email address.',
}
const error = computed(() => ERRORS[route.query.error] ?? '')
</script>

<template>
  <main class="mx-auto flex min-h-[calc(100dvh-4.5rem)] max-w-sm flex-col justify-center px-6">
    <div class="rounded-2xl bg-white p-6 text-center shadow-sm ring-1 ring-slate-200">
      <h1 class="text-2xl font-bold">Game servers</h1>
      <p class="mt-2 text-sm text-slate-600">
        Sign in with Google to turn the game servers on and off.
      </p>
      <p v-if="error" class="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{{ error }}</p>
      <a
        v-if="session.googleConfigured"
        href="/api/auth/google/login"
        class="mt-6 block rounded-lg bg-slate-900 px-4 py-3 font-semibold text-white hover:bg-slate-800"
      >
        Sign in with Google
      </a>
      <p v-else class="mt-6 text-sm text-slate-500">Google sign-in isn't set up on this server.</p>
    </div>
  </main>
</template>
