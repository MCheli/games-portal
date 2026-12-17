<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { api, ApiError } from '@/api/client'

// The game's phase in plain words, and (when opened) a live tail of its server log.
// Lines are filtered and redacted by the server and shown here as plain text (Vue escapes).
const props = defineProps({
  slug: { type: String, required: true },
  name: { type: String, required: true },
  // The card's live status: off games aren't polled until someone opens the log.
  status: { type: String, required: true },
})
const emit = defineEmits(['phase'])

const OPEN_EVERY = 4000
const CLOSED_EVERY = 15000

const open = ref(false)
const data = ref(null)
const error = ref('')
const screen = ref(null)
let timer = null
let stuckToBottom = true

const phase = computed(() => data.value?.phase ?? null)
const phaseClass = computed(
  () =>
    ({
      ready: 'is-running',
      loading_world: 'is-starting',
      updating: 'is-starting',
      starting: 'is-starting',
      stopping: 'is-stopping',
      stopped: 'is-off',
      crashed: 'is-unknown',
    })[phase.value?.key] ?? 'is-unknown',
)

async function load() {
  try {
    data.value = await api.get(`/games/${encodeURIComponent(props.slug)}/logs`)
    error.value = ''
    emit('phase', data.value.phase)
    if (open.value && stuckToBottom) {
      await nextTick()
      if (screen.value) screen.value.scrollTop = screen.value.scrollHeight
    }
    schedule()
  } catch (e) {
    error.value = e.message
    // 429: wait as long as the server asked (the message says so); else retry gently.
    schedule(e instanceof ApiError && e.status === 429 ? 30000 : CLOSED_EVERY)
  }
}

function schedule(ms) {
  clearTimeout(timer)
  const active = open.value || props.status !== 'off'
  if (!active || document.visibilityState === 'hidden') return
  timer = setTimeout(load, ms ?? (open.value ? OPEN_EVERY : CLOSED_EVERY))
}

function onScroll() {
  const el = screen.value
  if (el) stuckToBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 24
}

function toggle() {
  open.value = !open.value
  stuckToBottom = true
  if (open.value) load()
  else schedule()
}

function onVisible() {
  if (document.visibilityState === 'visible' && (open.value || props.status !== 'off')) load()
}
document.addEventListener('visibilitychange', onVisible)

watch(
  () => props.status,
  (now) => {
    if (now === 'off' && !open.value) {
      clearTimeout(timer)
      data.value = null
      emit('phase', null)
    } else {
      load()
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  clearTimeout(timer)
  document.removeEventListener('visibilitychange', onVisible)
})
</script>

<template>
  <section class="space-y-2" :aria-label="`Server log for ${name}`">
    <div
      v-if="phase"
      class="flex items-start gap-2.5 rounded-lg border border-line bg-ink-3/60 px-3 py-2"
      :class="phaseClass"
      data-test="phase"
    >
      <span class="led mt-1 shrink-0" aria-hidden="true"></span>
      <p class="min-w-0 text-sm">
        <strong class="pixel mr-1.5 text-[0.625rem] uppercase" style="color: var(--glow)">{{
          phase.label
        }}</strong>
        <span class="text-muted">{{ phase.detail }}</span>
      </p>
    </div>

    <button
      type="button"
      class="link-btn flex w-full items-center justify-between border border-line"
      :aria-expanded="open"
      data-test="log-toggle"
      @click="toggle"
    >
      <span>{{ open ? 'Hide server log' : 'Show server log' }}</span>
      <span aria-hidden="true">{{ open ? '[-]' : '[+]' }}</span>
    </button>

    <div v-if="open" class="overflow-hidden rounded-lg border-2 border-neon-lime/50 bg-black">
      <div
        class="flex items-center justify-between border-b border-neon-lime/30 px-3 py-1.5 text-[0.625rem]"
      >
        <span class="pixel flex items-center gap-2 text-neon-lime is-running"
          ><span class="led blink" aria-hidden="true"></span>LIVE</span
        >
        <span class="crt text-base text-neon-lime/80">last {{ data?.lines.length ?? 0 }} lines</span>
      </div>
      <div
        ref="screen"
        class="crt h-64 overflow-y-auto px-3 py-2 text-[1.05rem] leading-[1.15] text-neon-lime [text-shadow:0_0_6px_rgb(141_255_90/0.45)] sm:h-72"
        role="log"
        aria-live="off"
        tabindex="0"
        data-test="log-lines"
        @scroll="onScroll"
      >
        <p v-if="error" class="text-neon-red">{{ error }}</p>
        <p v-else-if="!data" class="blink">Connecting…</p>
        <p v-else-if="data.note" class="text-neon-amber">{{ data.note }}</p>
        <p v-if="data && !data.lines.length && !data.note" class="text-neon-lime/70">
          No log yet. It appears here as soon as the server starts.
        </p>
        <div v-for="(line, i) in data?.lines ?? []" :key="i" class="break-words whitespace-pre-wrap">
          {{ line }}
        </div>
      </div>
      <p class="border-t border-neon-lime/30 px-3 py-1.5 text-xs text-muted">
        Refreshes every few seconds. Passwords, IP addresses, player ids and admin commands are
        hidden.
      </p>
    </div>
  </section>
</template>
