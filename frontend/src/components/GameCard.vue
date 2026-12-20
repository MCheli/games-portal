<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import JoinPanel from '@/components/JoinPanel.vue'
import LogPanel from '@/components/LogPanel.vue'
import PeoplePanel from '@/components/PeoplePanel.vue'
import { describePlan, formatAgo, formatEastern, formatUntil, STATUS_LABELS } from '@/lib/time'

const props = defineProps({
  game: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  now: { type: Number, default: () => Date.now() },
  // What the last button did ({ ok, text }) or null.
  result: { type: Object, default: null },
  // The signed-in user's email, to say "you" in the last-change line.
  me: { type: String, default: '' },
})
const emit = defineEmits(['act', 'changed'])

const PRESETS = [
  { label: '6 hours', short: '6h', hours: 6 },
  { label: '1 day', short: '1 day', hours: 24 },
  { label: '3 days', short: '3 days', hours: 72 },
]

const mode = computed(() => (props.game.desired.wants_running ? props.game.desired.mode : 'off'))
const plan = computed(() => describePlan(props.game.desired, props.now))
const statusLabel = computed(() => STATUS_LABELS[props.game.status] ?? props.game.status)
// The cabinet's neon colour and LED follow the live status (main.css .is-*).
const statusClass = computed(
  () =>
    ({
      running: 'is-running',
      starting: 'is-starting',
      stopping: 'is-stopping',
      off: 'is-off',
    })[props.game.status] ?? 'is-unknown',
)
// One line of arcade flavour under the status; plain words, the pill says the state.
const tagline = computed(
  () =>
    ({
      running: 'Online. Jump in!',
      starting: 'Booting up…',
      stopping: 'Saving the world and shutting down…',
      off: 'Standby. Press a button to power on.',
    })[props.game.status] ?? "Can't read the server right now.",
)

// How long a start has been going, against the game's usual start time.
const startedMinutes = computed(() =>
  props.game.started_at
    ? Math.max(0, Math.floor((props.now - new Date(props.game.started_at).getTime()) / 60000))
    : null,
)
const slowStart = computed(
  () =>
    startedMinutes.value != null &&
    startedMinutes.value > Math.max(props.game.typical_start_minutes * 1.5, 5),
)

// Who changed the plan last, and when: "Timer set by jake@example.com · 1h ago".
const lastChange = computed(() => {
  const d = props.game.desired
  if (!d?.set_at || !(d.set_by_name || d.set_by)) return ''
  // A first name (or the part before the @) from the API; never someone else's address.
  const who =
    d.set_by && props.me && d.set_by.toLowerCase() === props.me.toLowerCase()
      ? 'you'
      : d.set_by_name || 'someone'
  const ago = formatAgo(d.set_at, props.now)
  if (d.set_by === 'system') return `Turned off automatically when its time ran out · ${ago}`
  const what = { off: 'Turned off', on_until: 'Timer set', always_on: 'Set to always on' }[d.mode]
  return what ? `${what} by ${who} · ${ago}` : ''
})

// Hover: the Eastern time, and for admins (who get the address) who exactly.
const lastChangeTitle = computed(() => {
  const d = props.game.desired
  const when = formatEastern(d?.set_at)
  return d?.set_by?.includes('@') && d.set_by !== props.me ? `${when} · ${d.set_by}` : when
})

// The CRT power-on effect: when a game goes from off/stopping to starting/running (seen by the
// 15 s poll or right after a button), and right away when someone presses a turn-on button.
// The plain-words phase from the log panel (null until known, or while off).
const livePhase = ref(null)

const powering = ref(false)
let powerTimer = null
function powerOn() {
  powering.value = false
  clearTimeout(powerTimer)
  requestAnimationFrame(() => {
    powering.value = true
    powerTimer = setTimeout(() => (powering.value = false), 1400)
  })
}
watch(
  () => props.game.status,
  (now, before) => {
    if (['off', 'stopping'].includes(before) && ['starting', 'running'].includes(now)) powerOn()
  },
)
onUnmounted(() => clearTimeout(powerTimer))

function act(action, hours) {
  if (mode.value === 'off' && (action === 'on_for' || action === 'always_on')) powerOn()
  if (hours === undefined) emit('act', action)
  else emit('act', action, hours)
}
// The action the hour buttons do, and how the row is labelled, for the current plan.
const hoursAction = computed(
  () => ({ off: 'on_for', on_until: 'extend', always_on: 'off_after' })[mode.value],
)
const hoursLabel = computed(
  () => ({ off: 'Turn on for', on_until: 'Extend by', always_on: 'Turn off after' })[mode.value],
)

const customOpen = ref(false)
const customFor = ref('')
const customHours = ref('')

function openCustom(action) {
  customFor.value = action
  customHours.value = ''
  customError.value = ''
  customOpen.value = true
}

const customError = ref('')
const customLabel = computed(
  () =>
    ({ on_for: 'Turn on for', extend: 'Extend by', off_after: 'Turn off after' })[
      customFor.value
    ],
)

function submitCustom() {
  const hours = Number(customHours.value)
  if (customHours.value === '' || !Number.isFinite(hours) || hours < 0.25 || hours > 720) {
    customError.value = 'Enter a number of hours from 0.25 (15 minutes) to 720 (30 days).'
    return
  }
  customError.value = ''
  act(customFor.value, hours)
  customOpen.value = false
}

function cancelCustom() {
  customOpen.value = false
  customError.value = ''
}

function turnOffNow() {
  if (window.confirm(`Turn ${props.game.display_name} off now? Anyone playing will be disconnected.`)) {
    emit('act', 'off_now')
  }
}
</script>

<template>
  <article
    class="cabinet flex flex-col"
    :class="[statusClass, powering ? 'power-on' : '']"
    :data-status="game.status"
  >
    <div v-if="powering" class="power-flash" aria-hidden="true">
      <span class="neon-title text-xl">POWER ON</span>
    </div>

    <header class="cabinet-marquee flex items-center justify-between gap-3 px-4 py-3 sm:px-5">
      <h2 class="pixel min-w-0 text-[0.8125rem] leading-snug text-white sm:text-sm">
        {{ game.display_name }}
      </h2>
      <span class="status-pill shrink-0" role="status">
        <span class="led" aria-hidden="true"></span>
        <span data-test="status">{{ statusLabel }}</span>
      </span>
    </header>

    <div class="flex flex-1 flex-col gap-4 p-4 sm:p-5">
      <div>
        <p class="crt text-2xl leading-none text-white" data-test="plan">
          <span>{{ plan }}</span>
          <template v-if="mode === 'on_until'">
            <span class="text-muted" :title="formatEastern(game.desired.until)">
              · off at {{ formatUntil(game.desired.until, now) }}</span
            >
          </template>
        </p>
        <p v-if="!livePhase" class="mt-1.5 text-sm text-muted">{{ tagline }}</p>
        <div v-if="game.status === 'starting'" class="mt-3">
          <div class="loading-bar" aria-hidden="true"></div>
          <p class="mt-2 text-sm text-neon-amber" data-test="start-progress">
            <template v-if="startedMinutes != null"
              >Started {{ startedMinutes < 1 ? 'just now' : `${startedMinutes} min ago` }} ·
            </template>
            Usually ready in about {{ game.typical_start_minutes }} minutes.
          </p>
          <p v-if="slowStart" class="mt-1 text-sm text-neon-amber" data-test="slow-start">
            Taking longer than usual. The server log below shows what it's doing.
          </p>
        </div>
        <p v-else-if="game.status === 'stopping'" class="mt-2 text-sm text-neon-amber">
          Saving the world first; this usually takes a minute or two.
        </p>
        <p
          v-if="lastChange"
          class="mt-2 text-xs text-muted"
          :title="lastChangeTitle"
          data-test="last-change"
        >
          {{ lastChange }}
        </p>
      </div>

      <LogPanel
        :slug="game.slug"
        :name="game.display_name"
        :status="game.status"
        @phase="(p) => (livePhase = p)"
      />

      <PeoplePanel
        v-if="game.people"
        :slug="game.slug"
        :name="game.display_name"
        :people="game.people"
        :now="now"
        @changed="emit('changed')"
      />

      <JoinPanel v-if="game.join" :join="game.join" :name="game.display_name" />

      <div>
        <p class="label-pixel mb-2">{{ hoursLabel }}</p>
        <div class="grid grid-cols-4 gap-2">
          <button
            v-for="p in PRESETS"
            :key="p.hours"
            type="button"
            :disabled="busy"
            class="arcade-btn px-1"
            :data-test="`${hoursAction}-${p.hours}`"
            @click="act(hoursAction, p.hours)"
          >
            {{ mode === 'on_until' ? '+' + p.short : p.short }}
          </button>
          <button
            type="button"
            :disabled="busy"
            class="arcade-btn arcade-btn--ghost px-1"
            @click="openCustom(hoursAction)"
          >
            Custom
          </button>
        </div>
      </div>

      <div v-if="mode === 'on_until'">
        <p class="label-pixel mb-2">Turn off after</p>
        <button
          type="button"
          :disabled="busy"
          class="arcade-btn arcade-btn--violet w-full"
          @click="openCustom('off_after')"
        >
          Set a new end time…
        </button>
      </div>

      <form
        v-if="customOpen"
        class="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-ink p-2"
        novalidate
        data-test="custom-form"
        @submit.prevent="submitCustom"
        @keydown.esc="cancelCustom"
      >
        <label class="label-pixel w-full" :for="`hours-${game.slug}`">{{ customLabel }}</label>
        <input
          :id="`hours-${game.slug}`"
          v-model="customHours"
          type="number"
          inputmode="decimal"
          min="0.25"
          max="720"
          step="0.25"
          placeholder="Hours"
          class="field mt-0 w-24"
          :aria-invalid="customError ? 'true' : undefined"
          :aria-describedby="customError ? `hours-err-${game.slug}` : undefined"
          autofocus
        />
        <span class="text-sm text-muted">hours</span>
        <button type="submit" :disabled="busy" class="arcade-btn arcade-btn--sm ml-auto">OK</button>
        <button type="button" class="link-btn" @click="cancelCustom">Cancel</button>
        <p
          v-if="customError"
          :id="`hours-err-${game.slug}`"
          class="w-full text-sm text-neon-red"
          role="alert"
          data-test="custom-error"
        >
          {{ customError }}
        </p>
      </form>

      <div class="mt-auto grid grid-cols-2 gap-2 pt-1">
        <button
          v-if="mode !== 'always_on'"
          type="button"
          :disabled="busy"
          class="arcade-btn arcade-btn--pink"
          :class="mode === 'off' ? 'col-span-2' : ''"
          data-test="always-on"
          @click="act('always_on')"
        >
          Keep always on
        </button>
        <button
          v-if="mode !== 'off'"
          type="button"
          :disabled="busy"
          class="arcade-btn arcade-btn--red"
          :class="mode === 'always_on' ? 'col-span-2' : ''"
          data-test="off-now"
          @click="turnOffNow"
        >
          Turn off now
        </button>
      </div>
      <p v-if="busy" class="blink text-sm text-muted" role="status" data-test="act-busy">
        Sending…
      </p>
      <p
        v-else-if="result"
        class="notice"
        :class="result.ok ? 'notice--ok' : 'notice--error'"
        :role="result.ok ? 'status' : 'alert'"
        data-test="act-result"
      >
        {{ result.text }}
      </p>
    </div>
  </article>
</template>
