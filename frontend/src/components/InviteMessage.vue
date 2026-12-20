<script setup>
import { onMounted, ref } from 'vue'
import { api } from '@/api/client'

// Admins only: the ready-to-send invite for one person (every game they can run, the link,
// which address to sign in with, how to turn a game on), to copy and send yourself. The site
// sends nothing.
const props = defineProps({
  email: { type: String, required: true },
})
const emit = defineEmits(['close'])

const invite = ref(null)
const error = ref('')
const copied = ref('')
const box = ref(null)

async function load() {
  error.value = ''
  try {
    invite.value = await api.post('/admin/invite-message', { email: props.email })
  } catch (e) {
    error.value = e.message
  }
}

let timer = null
async function copy() {
  clearTimeout(timer)
  try {
    await navigator.clipboard.writeText(invite.value.text)
    copied.value = 'Copied!'
  } catch {
    // Clipboard blocked: select the text so a long-press or Ctrl+C still works.
    box.value?.select()
    copied.value = 'Select and copy it'
  }
  timer = setTimeout(() => (copied.value = ''), 2500)
}

onMounted(load)
</script>

<template>
  <section
    class="space-y-2 rounded-lg border border-neon-cyan/50 bg-ink p-3"
    :aria-label="`Invite message for ${email}`"
    data-test="invite-message"
  >
    <div class="flex items-center justify-between gap-2">
      <p class="label-pixel text-neon-cyan">Invite message</p>
      <button
        type="button"
        class="link-btn"
        :aria-label="`Close the invite message for ${email}`"
        @click="emit('close')"
      >
        Close
      </button>
    </div>
    <p v-if="error" class="notice notice--error" role="alert">{{ error }}</p>
    <p v-else-if="!invite" class="blink text-sm text-muted">Writing it…</p>
    <template v-else>
      <p class="text-xs text-muted">
        For <strong class="break-all text-text">{{ invite.email }}</strong> · {{ invite.games.join(', ') }}.
        Copy it and send it to them yourself (text, email, Discord…). The site doesn't send it.
      </p>
      <textarea
        ref="box"
        readonly
        :rows="9"
        class="field mt-0 resize-y text-sm"
        :value="invite.text"
        :aria-label="`Invite message text for ${email}`"
        data-test="invite-text"
        @focus="$event.target.select()"
      ></textarea>
      <button
        type="button"
        class="arcade-btn arcade-btn--cyan arcade-btn--sm"
        data-test="invite-copy"
        @click="copy"
      >
        {{ copied || 'Copy message' }}
      </button>
    </template>
  </section>
</template>
