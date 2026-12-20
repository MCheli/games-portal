<script setup>
import { computed, nextTick, ref } from 'vue'
import { api } from '@/api/client'
import { formatAgo, formatEastern } from '@/lib/time'

// Admins only: who can run this game, right on its card. Add an address (they get the invite
// email), remove one (after a confirm), or resend someone's invite. Saves the same list the
// admin page edits (PUT /api/admin/games/<slug>/managers).
const props = defineProps({
  slug: { type: String, required: true },
  name: { type: String, required: true },
  people: { type: Array, required: true },
  now: { type: Number, default: () => Date.now() },
})
const emit = defineEmits(['changed'])

const open = ref(false)
const email = ref('')
const busy = ref('')
const message = ref(null) // { ok: boolean, text: string }
const field = ref(null)

const emails = computed(() => props.people.map((p) => p.email))
const countLabel = computed(() =>
  props.people.length === 1 ? '1 person' : `${props.people.length} people`,
)
// Loose check (the server validates properly): something@something.something.
const looksLikeEmail = (v) => /^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/.test(v)

async function toggle() {
  open.value = !open.value
  message.value = null
  if (open.value && !props.people.length) {
    await nextTick()
    field.value?.focus()
  }
}

function inviteNote(invites = []) {
  const sent = invites.filter((i) => i.status === 'sent').map((i) => i.email)
  const failed = invites.filter((i) => i.status !== 'sent')
  return {
    sent: sent.length ? ` Invite emailed to ${sent.join(', ')}.` : '',
    failed: failed
      .map((i) => ` Invite email to ${i.email} couldn't be sent: ${i.detail || i.status}.`)
      .join(''),
  }
}

async function save(list, what, done) {
  busy.value = what
  message.value = null
  try {
    const r = await api.put(`/admin/games/${encodeURIComponent(props.slug)}/managers`, {
      emails: list,
    })
    const note = inviteNote(r?.invites)
    message.value = { ok: !note.failed, text: done + note.sent + note.failed }
    emit('changed')
    return true
  } catch (e) {
    message.value = { ok: false, text: e.message }
    return false
  } finally {
    busy.value = ''
  }
}

async function add() {
  const value = email.value.trim().toLowerCase()
  if (!looksLikeEmail(value)) {
    message.value = { ok: false, text: 'Enter one email address, like friend@gmail.com.' }
    field.value?.focus()
    return
  }
  if (emails.value.includes(value)) {
    message.value = { ok: true, text: `${value} can already run ${props.name}.` }
    return
  }
  if (await save([...emails.value, value], 'add', `Added ${value}.`)) email.value = ''
}

function remove(person) {
  const ok = window.confirm(
    `Remove ${person} from ${props.name}? They won't see it or be able to turn it on any more.`,
  )
  if (!ok) return
  return save(
    emails.value.filter((e) => e !== person),
    `remove|${person}`,
    `Removed ${person}.`,
  )
}

async function resend(person) {
  busy.value = `resend|${person}`
  message.value = null
  try {
    const r = await api.post(`/admin/games/${encodeURIComponent(props.slug)}/managers/invite`, {
      email: person,
    })
    message.value =
      r?.status === 'sent'
        ? { ok: true, text: `Invite emailed to ${person}.` }
        : { ok: false, text: `Invite to ${person} couldn't be sent: ${r?.detail || r?.status}.` }
  } catch (e) {
    message.value = { ok: false, text: e.message }
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <section class="space-y-2" :aria-label="`Who can run ${name}`" data-test="people">
    <button
      type="button"
      class="link-btn flex w-full items-center justify-between border border-line"
      :aria-expanded="open"
      :aria-controls="`people-${slug}`"
      data-test="people-toggle"
      @click="toggle"
    >
      <span
        >Who can run this <span class="text-neon-pink">({{ countLabel }})</span></span
      >
      <span aria-hidden="true">{{ open ? '[-]' : '[+]' }}</span>
    </button>

    <div
      v-if="open"
      :id="`people-${slug}`"
      class="space-y-3 rounded-lg border border-neon-pink/40 bg-ink p-3"
    >
      <ul v-if="people.length" class="divide-y divide-line" data-test="people-list">
        <li
          v-for="p in people"
          :key="p.email"
          class="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2 first:pt-0"
        >
          <div class="min-w-[min(100%,14rem)] flex-1">
            <p class="text-sm break-all text-text">{{ p.email }}</p>
            <p
              class="text-xs text-muted"
              :title="p.last_login_at ? formatEastern(p.last_login_at) : ''"
            >
              {{
                p.last_login_at
                  ? `Last signed in ${formatAgo(p.last_login_at, now)}`
                  : "Hasn't signed in yet"
              }}
            </p>
          </div>
          <span class="flex shrink-0 gap-1.5">
            <button
              type="button"
              class="arcade-btn arcade-btn--ghost arcade-btn--sm"
              :disabled="!!busy"
              :aria-label="`Resend the invite email to ${p.email}`"
              data-test="people-resend"
              @click="resend(p.email)"
            >
              {{ busy === `resend|${p.email}` ? 'Sending…' : 'Resend invite' }}
            </button>
            <button
              type="button"
              class="arcade-btn arcade-btn--red arcade-btn--sm"
              :disabled="!!busy"
              :aria-label="`Remove ${p.email} from ${name}`"
              data-test="people-remove"
              @click="remove(p.email)"
            >
              {{ busy === `remove|${p.email}` ? 'Removing…' : 'Remove' }}
            </button>
          </span>
        </li>
      </ul>
      <p v-else class="text-sm text-muted" data-test="people-empty">
        Nobody yet. Only you (the admin) can run {{ name }}.
      </p>

      <form class="flex flex-wrap items-end gap-2" novalidate @submit.prevent="add">
        <label class="label-pixel min-w-0 flex-1 basis-48"
          >Add someone (their Google email)
          <input
            ref="field"
            v-model="email"
            type="email"
            inputmode="email"
            autocomplete="off"
            placeholder="friend@gmail.com"
            class="field"
            data-test="people-email"
          />
        </label>
        <button
          type="submit"
          class="arcade-btn arcade-btn--pink arcade-btn--sm"
          :disabled="!!busy"
          data-test="people-add"
        >
          {{ busy === 'add' ? 'Adding…' : 'Add' }}
        </button>
      </form>
      <p class="text-xs text-muted">
        They get an email saying they can now run {{ name }}, and see it here once they sign in
        with that Google account. You can always run every game.
        <RouterLink :to="{ name: 'admin', hash: `#game-${slug}` }" class="underline hover:text-neon-cyan"
          >All settings for this game</RouterLink
        >
      </p>
      <p
        v-if="message"
        class="notice"
        :class="message.ok ? 'notice--ok' : 'notice--error'"
        :role="message.ok ? 'status' : 'alert'"
        data-test="people-message"
      >
        {{ message.text }}
      </p>
    </div>
  </section>
</template>
