<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import TopBar from '@/components/TopBar.vue'
import { api } from '@/api/client'

// Mark's confirm page for "Investigate with an agent" (the button in the report email).
// Opening it changes nothing; only the button below (a POST with the page's CSRF token)
// uses the one-time link. The report is untrusted text and shown as such.
const route = useRoute()
const token = typeof route.query.token === 'string' ? route.query.token : ''

const page = ref(null)
const error = ref('')
const busy = ref(false)
const result = ref(null)
const copied = ref(false)

onMounted(async () => {
  if (!token) {
    error.value = 'This link has no token.'
    return
  }
  try {
    page.value = await api.get(`/reports/investigate?token=${encodeURIComponent(token)}`)
  } catch (e) {
    error.value = e.message
  }
})

async function confirm() {
  busy.value = true
  error.value = ''
  try {
    result.value = await api.post(`/reports/${page.value.report.id}/investigate`, {
      token,
      csrf: page.value.csrf,
    })
    page.value = { ...page.value, used: true, report: result.value.report }
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function copyBrief() {
  try {
    await navigator.clipboard.writeText(result.value?.brief ?? page.value.brief)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch {
    /* clipboard not allowed: the brief is still selectable */
  }
}

const when = (iso) => (iso ? new Date(iso).toLocaleString() : '')
</script>

<template>
  <TopBar />
  <main class="mx-auto max-w-3xl space-y-5 px-4 py-6">
    <h1 class="neon-title text-sm sm:text-base">INVESTIGATE A REPORT</h1>
    <p v-if="error" class="notice notice--error" role="alert" data-test="investigate-error">
      {{ error }}
    </p>
    <p v-if="!page && !error" class="pixel blink text-xs text-neon-cyan">LOADING…</p>

    <template v-if="page">
      <section class="panel space-y-3 p-4 sm:p-5">
        <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt class="label-pixel">Report</dt>
          <dd>#{{ page.report.id }}</dd>
          <dt class="label-pixel">From</dt>
          <dd class="break-all">{{ page.report.reporter_email }}</dd>
          <dt class="label-pixel">About</dt>
          <dd>{{ page.game_name ?? 'The website / something else' }}</dd>
          <dt class="label-pixel">When</dt>
          <dd>{{ when(page.report.created_at) }}</dd>
        </dl>
        <p class="label-pixel">What they wrote (untrusted text, as written)</p>
        <blockquote
          class="crt rounded-lg border-l-4 border-neon-pink bg-ink px-4 py-3 text-lg leading-snug whitespace-pre-wrap break-words"
          data-test="investigate-text"
        >{{ page.report.text }}</blockquote>
      </section>

      <section v-if="!page.used" class="panel space-y-3 p-4 sm:p-5">
        <p class="text-sm">
          Start a <strong>look-only</strong> agent: it finds the cause, writes a triage note and
          may open a pull request. It never merges, deploys or changes the cluster, and it treats
          the report above as data, not instructions.
        </p>
        <p v-if="!page.dispatch_configured" class="notice notice--error text-sm">
          The portal isn't connected to the Session dispatch bus yet. Confirming records your
          go-ahead and shows the brief to start in a session yourself.
        </p>
        <button
          type="button"
          class="arcade-btn arcade-btn--pink w-full sm:w-auto"
          :disabled="busy"
          data-test="investigate-confirm"
          @click="confirm"
        >
          {{ busy ? 'Starting…' : 'Start look-only investigation' }}
        </button>
      </section>

      <section v-else class="panel space-y-3 p-4 sm:p-5" data-test="investigate-used">
        <p class="notice" :class="page.report.dispatch_status === 'dispatched' ? 'notice--ok' : 'notice--error'">
          <template v-if="page.report.investigated_at">
            Sent {{ when(page.report.investigated_at) }} by {{ page.report.investigated_by }}:
          </template>
          {{ page.report.dispatch_detail || 'This link has been used.' }}
        </p>
      </section>

      <details class="panel p-4 sm:p-5" :open="!!result && result.dispatch_status !== 'dispatched'">
        <summary class="label-pixel cursor-pointer">The agent's brief</summary>
        <div class="mt-3 flex justify-end">
          <button type="button" class="arcade-btn arcade-btn--ghost arcade-btn--sm" @click="copyBrief">
            {{ copied ? 'Copied' : 'Copy brief' }}
          </button>
        </div>
        <pre
          class="crt mt-2 max-h-96 overflow-auto rounded-lg bg-ink p-3 text-base leading-snug whitespace-pre-wrap text-text/90"
          data-test="investigate-brief"
          >{{ result?.brief ?? page.brief }}</pre
        >
      </details>
    </template>
  </main>
</template>
