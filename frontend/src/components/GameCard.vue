<script setup>
import { computed, ref } from 'vue'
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
const statusClass = computed(
  () =>
    ({
      running: 'bg-emerald-100 text-emerald-800',
      starting: 'bg-amber-100 text-amber-800',
      stopping: 'bg-orange-100 text-orange-800',
      off: 'bg-slate-200 text-slate-700',
    })[props.game.status] ?? 'bg-rose-100 text-rose-800',
)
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
  emit('act', customFor.value, hours)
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
  <article class="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-slate-200 sm:p-5">
    <header class="flex items-start justify-between gap-3">
      <h2 class="text-lg font-semibold leading-tight">{{ game.display_name }}</h2>
      <span
        class="shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold"
        :class="statusClass"
        data-test="status"
        >{{ statusLabel }}</span
      >
    </header>

    <p class="mt-1 text-sm text-slate-600" data-test="plan">
      <span class="font-medium text-slate-800">{{ plan }}</span>
      <template v-if="mode === 'on_until'"> · off at {{ formatUntil(game.desired.until) }}</template>
    </p>
    <p v-if="game.status === 'starting'" class="mt-1 text-sm text-amber-700">
      Usually ready in about {{ game.typical_start_minutes }} minutes.
    </p>

    <div
      v-if="game.connect_info"
      class="mt-3 flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 ring-1 ring-slate-200"
    >
      <code class="min-w-0 flex-1 truncate text-sm select-all" data-test="connect">{{
        game.connect_info
      }}</code>
      <button
        type="button"
        class="shrink-0 rounded-md px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-200"
        @click="copyConnect"
      >
        {{ copied ? 'Copied' : 'Copy' }}
      </button>
    </div>

    <div class="mt-4 space-y-3">
      <div>
        <p class="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
          {{ hoursLabel }}
        </p>
        <div class="grid grid-cols-4 gap-2">
          <button
            v-for="p in PRESETS"
            :key="p.hours"
            type="button"
            :disabled="busy"
            class="rounded-lg bg-emerald-600 px-2 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            :data-test="`${hoursAction}-${p.hours}`"
            @click="emit('act', hoursAction, p.hours)"
          >
            {{ mode === 'on_until' ? '+' + p.short : p.short }}
          </button>
          <button
            type="button"
            :disabled="busy"
            class="rounded-lg bg-white px-2 py-2.5 text-sm font-semibold text-emerald-700 ring-1 ring-emerald-600 hover:bg-emerald-50 disabled:opacity-50"
            @click="openCustom(hoursAction)"
          >
            Custom
          </button>
        </div>
      </div>

      <div v-if="mode === 'on_until'">
        <p class="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
          Turn off after
        </p>
        <button
          type="button"
          :disabled="busy"
          class="w-full rounded-lg bg-white px-3 py-2.5 text-sm font-semibold text-slate-700 ring-1 ring-slate-300 hover:bg-slate-50 disabled:opacity-50"
          @click="openCustom('off_after')"
        >
          Set a new end time…
        </button>
      </div>

      <form
        v-if="customOpen"
        class="flex items-center gap-2 rounded-lg bg-slate-50 p-2 ring-1 ring-slate-200"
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
          class="w-24 rounded-md border border-slate-300 px-2 py-2 text-sm"
          autofocus
        />
        <span class="text-sm text-slate-600">hours</span>
        <button
          type="submit"
          :disabled="busy"
          class="ml-auto rounded-md bg-emerald-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
        >
          OK
        </button>
        <button
          type="button"
          class="rounded-md px-2 py-2 text-sm text-slate-600"
          @click="customOpen = false"
        >
          Cancel
        </button>
      </form>

      <div class="grid grid-cols-2 gap-2">
        <button
          v-if="mode !== 'always_on'"
          type="button"
          :disabled="busy"
          class="rounded-lg bg-slate-800 px-3 py-2.5 text-sm font-semibold text-white hover:bg-slate-900 disabled:opacity-50"
          :class="mode === 'off' ? 'col-span-2' : ''"
          data-test="always-on"
          @click="emit('act', 'always_on')"
        >
          Keep always on
        </button>
        <button
          v-if="mode !== 'off'"
          type="button"
          :disabled="busy"
          class="rounded-lg bg-rose-600 px-3 py-2.5 text-sm font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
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
