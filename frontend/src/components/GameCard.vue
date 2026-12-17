<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { describePlan, formatUntil, STATUS_LABELS } from '@/lib/time'

const props = defineProps({
  game: { type: Object, required: true },
  busy: { type: Boolean, default: false },
  now: { type: Number, default: () => Date.now() },
})
const emit = defineEmits(['act'])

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

// The CRT power-on effect: when a game goes from off/stopping to starting/running (seen by the
// 15 s poll or right after a button), and right away when someone presses a turn-on button.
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
const copied = ref(false)

function openCustom(action) {
  customFor.value = action
  customHours.value = ''
  customOpen.value = true
}

function submitCustom() {
  const hours = Number(customHours.value)
  if (!Number.isFinite(hours) || hours <= 0) return
  act(customFor.value, hours)
  customOpen.value = false
}

function turnOffNow() {
  if (window.confirm(`Turn ${props.game.display_name} off now? Anyone playing will be disconnected.`)) {
    emit('act', 'off_now')
  }
}

async function copyConnect() {
  try {
    await navigator.clipboard.writeText(props.game.connect_info)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch {
    /* clipboard not allowed: the text is still selectable */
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
            <span class="text-muted"> · off at {{ formatUntil(game.desired.until) }}</span>
          </template>
        </p>
        <p class="mt-1.5 text-sm text-muted">{{ tagline }}</p>
        <div v-if="game.status === 'starting'" class="mt-3">
          <div class="loading-bar" aria-hidden="true"></div>
          <p class="mt-2 text-sm text-neon-amber">
            Usually ready in about {{ game.typical_start_minutes }} minutes.
          </p>
        </div>
      </div>

      <div
        v-if="game.connect_info"
        class="flex items-center gap-2 rounded-lg border border-line bg-ink px-3 py-2"
      >
        <code
          class="crt min-w-0 flex-1 truncate text-xl text-neon-cyan select-all"
          data-test="connect"
          >{{ game.connect_info }}</code
        >
        <button type="button" class="arcade-btn arcade-btn--ghost arcade-btn--sm" @click="copyConnect">
          {{ copied ? 'Copied' : 'Copy' }}
        </button>
      </div>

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
        @submit.prevent="submitCustom"
      >
        <label class="sr-only" :for="`hours-${game.slug}`">Hours</label>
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
          autofocus
        />
        <span class="text-sm text-muted">hours</span>
        <button type="submit" :disabled="busy" class="arcade-btn arcade-btn--sm ml-auto">OK</button>
        <button type="button" class="link-btn" @click="customOpen = false">Cancel</button>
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
    </div>
  </article>
</template>
