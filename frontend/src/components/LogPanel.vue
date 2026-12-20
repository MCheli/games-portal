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

// Following: new lines appear and the view stays on the newest one. Paused: the lines on
// screen stay put (the server keeps a rolling tail, so live updates would shift them while
// someone reads), and the header says whether newer lines are waiting.
const following = ref(true)
const frozen = ref([])
const expanded = ref(false)
const copied = ref('')
const WRAP_KEY = 'games.logWrap'
const wrap = ref(readWrap())

function readWrap() {
  try {
    return localStorage.getItem(WRAP_KEY) !== 'off'
  } catch {
    return true
  }
}

const liveLines = computed(() => data.value?.lines ?? [])
const lines = computed(() => (following.value ? liveLines.value : frozen.value))
const newerWaiting = computed(
  () => !following.value && liveLines.value.join('\n') !== frozen.value.join('\n'),
)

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

async function toBottom() {
  await nextTick()
  if (screen.value) screen.value.scrollTop = screen.value.scrollHeight
}

async function load() {
  try {
    data.value = await api.get(`/games/${encodeURIComponent(props.slug)}/logs`)
    error.value = ''
    emit('phase', data.value.phase)
    if (open.value && following.value) await toBottom()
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

// Paused by scrolling up (scrolling back down follows again) or by the button (stays paused).
let pausedByScroll = false
function pause(byScroll = false) {
  if (!following.value) return
  frozen.value = [...liveLines.value]
  following.value = false
  pausedByScroll = byScroll
}

function follow() {
  following.value = true
  frozen.value = []
  toBottom()
}

// Scrolling up to read pauses; scrolling back to the bottom follows again.
function onScroll() {
  const el = screen.value
  if (!el) return
  const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 24
  if (!atBottom && following.value) pause(true)
  else if (atBottom && !following.value && pausedByScroll) follow()
}

function toggle() {
  open.value = !open.value
  following.value = true
  frozen.value = []
  if (open.value) load()
  else {
    closeExpanded()
    schedule()
  }
}

function toggleWrap() {
  wrap.value = !wrap.value
  try {
    localStorage.setItem(WRAP_KEY, wrap.value ? 'on' : 'off')
  } catch {
    /* storage blocked: the choice lasts until the page reloads */
  }
}

let copiedTimer = null
async function copy() {
  clearTimeout(copiedTimer)
  try {
    await navigator.clipboard.writeText(lines.value.join('\n'))
    copied.value = 'Copied!'
  } catch {
    copied.value = "Couldn't copy"
  }
  copiedTimer = setTimeout(() => (copied.value = ''), 2000)
}

// Full screen: the same log box moves to <body> (Teleport) as a modal; Escape or the
// button brings it back. The page behind doesn't scroll meanwhile.
const expandBtn = ref(null)
function onKey(e) {
  if (e.key === 'Escape') closeExpanded()
}
async function openExpanded() {
  expanded.value = true
  document.body.style.overflow = 'hidden'
  document.addEventListener('keydown', onKey)
  await nextTick()
  screen.value?.focus()
  if (following.value) toBottom()
}
async function closeExpanded() {
  if (!expanded.value) return
  expanded.value = false
  document.body.style.overflow = ''
  document.removeEventListener('keydown', onKey)
  await nextTick()
  if (following.value) toBottom()
  expandBtn.value?.focus()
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
  clearTimeout(copiedTimer)
  closeExpanded()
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

    <Teleport to="body" :disabled="!expanded">
      <div v-if="expanded" class="fixed inset-0 z-50 bg-black/80" aria-hidden="true"></div>
      <div
        v-if="open"
        class="flex flex-col overflow-hidden rounded-lg border-2 border-neon-lime/50 bg-black"
        :class="
          expanded
            ? 'fixed inset-2 z-50 sm:inset-6'
            : ''
        "
        :role="expanded ? 'dialog' : undefined"
        :aria-modal="expanded ? 'true' : undefined"
        :aria-label="expanded ? `Server log for ${name}` : undefined"
        data-test="log-box"
      >
        <div
          class="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-neon-lime/30 px-2 py-1.5 sm:px-3"
        >
          <span
            v-if="following"
            class="pixel flex items-center gap-2 text-[0.625rem] text-neon-lime is-running"
            data-test="log-state"
            ><span class="led blink" aria-hidden="true"></span>LIVE</span
          >
          <span
            v-else
            class="pixel flex items-center gap-2 text-[0.625rem] text-neon-amber is-starting"
            data-test="log-state"
            ><span class="led" aria-hidden="true"></span>PAUSED</span
          >
          <span class="crt text-base text-neon-lime/80" :title="expanded ? '' : name"
            >{{ expanded ? name + ' · ' : '' }}last {{ lines.length }} lines</span
          >
          <span class="ml-auto flex flex-wrap items-center justify-end gap-1">
            <button
              type="button"
              class="link-btn log-tool"
              :class="following ? '' : 'is-paused'"
              :aria-pressed="!following"
              data-test="log-pause"
              @click="following ? pause() : follow()"
            >
              {{ following ? 'Pause' : newerWaiting ? 'Show newest' : 'Resume' }}
            </button>
            <button
              type="button"
              class="link-btn log-tool"
              :aria-pressed="wrap"
              data-test="log-wrap"
              @click="toggleWrap"
            >
              Wrap {{ wrap ? 'on' : 'off' }}
            </button>
            <button
              type="button"
              class="link-btn log-tool"
              :disabled="!lines.length"
              data-test="log-copy"
              @click="copy"
            >
              {{ copied || 'Copy' }}
            </button>
            <button
              ref="expandBtn"
              type="button"
              class="link-btn log-tool"
              :aria-label="expanded ? 'Close full screen log' : 'Open the log full screen'"
              data-test="log-expand"
              @click="expanded ? closeExpanded() : openExpanded()"
            >
              {{ expanded ? 'Close' : 'Full screen' }}
            </button>
          </span>
        </div>
        <div
          ref="screen"
          class="crt log-screen px-3 py-2 text-[1.05rem] leading-[1.15] text-neon-lime [text-shadow:0_0_6px_rgb(141_255_90/0.45)]"
          :class="[
            expanded ? 'min-h-0 flex-1 sm:text-[1.2rem]' : 'h-80 max-h-[70vh] resize-y sm:h-96',
            wrap ? 'overflow-y-auto' : 'overflow-auto',
          ]"
          role="log"
          aria-live="off"
          :aria-label="`Server log lines for ${name}`"
          tabindex="0"
          data-test="log-lines"
          @scroll="onScroll"
        >
          <p v-if="error" class="text-neon-red">{{ error }}</p>
          <p v-else-if="!data" class="blink">Connecting…</p>
          <p v-else-if="data.note" class="text-neon-amber">{{ data.note }}</p>
          <p v-if="data && !lines.length && !data.note" class="text-neon-lime/70">
            No log yet. It appears here as soon as the server starts.
          </p>
          <div
            v-for="(line, i) in lines"
            :key="i"
            :class="wrap ? 'break-words whitespace-pre-wrap' : 'w-max whitespace-pre'"
          >
            {{ line }}
          </div>
        </div>
        <p
          v-if="newerWaiting"
          class="border-t border-neon-amber/40 px-3 py-1.5 text-xs text-neon-amber"
          role="status"
          data-test="log-newer"
        >
          Newer lines are waiting. Press Show newest to see them.
        </p>
        <p class="border-t border-neon-lime/30 px-3 py-1.5 text-xs text-muted">
          Refreshes every few seconds; scroll up or press Pause to read. Passwords, IP
          addresses, player ids and admin commands are hidden.
        </p>
      </div>
    </Teleport>
  </section>
</template>
