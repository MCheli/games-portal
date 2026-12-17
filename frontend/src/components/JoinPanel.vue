<script setup>
import { ref } from 'vue'

// How to join one game: the address with a copy button, and the steps from the admin page.
// Everything here is plain text (Vue escapes it).
const props = defineProps({
  join: { type: Object, required: true },
  name: { type: String, required: true },
})

const copied = ref(false)
async function copy() {
  try {
    await navigator.clipboard.writeText(props.join.address)
    copied.value = true
    setTimeout(() => (copied.value = false), 1500)
  } catch {
    /* clipboard not allowed: the address is still selectable */
  }
}
</script>

<template>
  <section
    class="rounded-xl border-2 border-neon-cyan/60 bg-ink p-3 shadow-[0_0_18px_rgb(59_232_255/0.15)] sm:p-4"
    :aria-label="`How to join ${name}`"
    data-test="join"
  >
    <div class="flex items-center justify-between gap-2">
      <h3 class="pixel text-[0.6875rem] text-neon-cyan uppercase">How to join</h3>
      <span v-if="join.port" class="label-pixel" data-test="join-port">Port {{ join.port }}</span>
    </div>

    <div v-if="join.address" class="mt-2.5 flex items-center gap-2">
      <code
        class="crt min-w-0 flex-1 rounded-md bg-ink-3 px-2.5 py-1.5 text-[1.2rem] leading-tight break-all sm:text-[1.45rem] text-white select-all"
        data-test="connect"
        >{{ join.address }}</code
      >
      <button
        type="button"
        class="arcade-btn arcade-btn--cyan arcade-btn--sm shrink-0"
        :aria-label="`Copy the address for ${name}`"
        data-test="copy-address"
        @click="copy"
      >
        {{ copied ? 'Copied!' : 'Copy' }}
      </button>
    </div>
    <p v-else class="mt-2 text-sm text-muted">Mark hasn't added the address yet.</p>

    <ol v-if="join.steps.length" class="mt-3 space-y-1.5" data-test="join-steps">
      <li v-for="(step, i) in join.steps" :key="i" class="flex gap-2.5 text-sm leading-snug">
        <span class="pixel mt-0.5 shrink-0 text-[0.625rem] text-neon-pink">{{ i + 1 }}.</span>
        <span class="text-text/90">{{ step }}</span>
      </li>
    </ol>
  </section>
</template>
