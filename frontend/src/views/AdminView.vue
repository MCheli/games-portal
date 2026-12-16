<script setup>
import { onMounted, reactive, ref } from 'vue'
import TopBar from '@/components/TopBar.vue'
import { api } from '@/api/client'

const games = ref([])
const audit = ref([])
const users = ref([])
const error = ref('')
const saved = ref('')
const drafts = reactive({})
const blank = () => ({
  slug: '',
  display_name: '',
  namespace: '',
  deployment: '',
  connect_info: '',
  typical_start_minutes: 5,
  managers: '',
})
const newGame = reactive(blank())
const showAdd = ref(false)

const parseEmails = (text) =>
  text
    .split(/[\s,;]+/)
    .map((e) => e.trim())
    .filter(Boolean)

function draftFor(g) {
  drafts[g.slug] = {
    display_name: g.display_name,
    namespace: g.namespace,
    deployment: g.deployment,
    connect_info: g.connect_info,
    typical_start_minutes: g.typical_start_minutes,
    managers: g.managers.join('\n'),
  }
}

async function load() {
  try {
    const [g, a, u] = await Promise.all([
      api.get('/admin/games'),
      api.get('/admin/audit?limit=200'),
      api.get('/admin/users'),
    ])
    games.value = g
    audit.value = a
    users.value = u
    g.forEach(draftFor)
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

async function run(fn, message) {
  saved.value = ''
  try {
    await fn()
    error.value = ''
    saved.value = message
    await load()
  } catch (e) {
    error.value = e.message
  }
}

function saveGame(slug) {
  const d = drafts[slug]
  return run(async () => {
    await api.patch(`/admin/games/${slug}`, {
      display_name: d.display_name,
      namespace: d.namespace,
      deployment: d.deployment,
      connect_info: d.connect_info,
      typical_start_minutes: Number(d.typical_start_minutes),
    })
    await api.put(`/admin/games/${slug}/managers`, { emails: parseEmails(d.managers) })
  }, `Saved ${d.display_name}.`)
}

function addGame() {
  return run(async () => {
    await api.post('/admin/games', {
      ...newGame,
      typical_start_minutes: Number(newGame.typical_start_minutes),
      managers: parseEmails(newGame.managers),
    })
    Object.assign(newGame, blank())
    showAdd.value = false
  }, 'Game added. It starts off.')
}

const when = (iso) =>
  iso
    ? new Date(iso).toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
    : 'never'

onMounted(load)

const input = 'mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm'
const label = 'block text-xs font-semibold uppercase tracking-wide text-slate-500'
</script>

<template>
  <TopBar />
  <main class="mx-auto max-w-3xl space-y-6 px-4 py-5">
    <p v-if="error" class="rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{{ error }}</p>
    <p v-if="saved" class="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{{ saved }}</p>

    <section>
      <div class="mb-3 flex items-center justify-between">
        <h1 class="text-xl font-bold">Games</h1>
        <button
          type="button"
          class="rounded-lg bg-slate-900 px-3 py-2 text-sm font-semibold text-white"
          @click="showAdd = !showAdd"
        >
          {{ showAdd ? 'Cancel' : 'Add a game' }}
        </button>
      </div>

      <form
        v-if="showAdd"
        class="mb-4 grid gap-3 rounded-2xl bg-white p-4 ring-1 ring-slate-200 sm:grid-cols-2"
        @submit.prevent="addGame"
      >
        <label :class="label"
          >Slug (URL name)<input v-model="newGame.slug" :class="input" required
        /></label>
        <label :class="label"
          >Name<input v-model="newGame.display_name" :class="input" required
        /></label>
        <label :class="label"
          >Namespace<input v-model="newGame.namespace" :class="input" required
        /></label>
        <label :class="label"
          >Deployment<input v-model="newGame.deployment" :class="input" required
        /></label>
        <label :class="label"
          >How to connect<input v-model="newGame.connect_info" :class="input"
        /></label>
        <label :class="label"
          >Typical start (minutes)<input
            v-model="newGame.typical_start_minutes"
            type="number"
            min="1"
            max="120"
            :class="input"
        /></label>
        <label :class="label" class="sm:col-span-2"
          >Manager emails (one per line)<textarea
            v-model="newGame.managers"
            rows="3"
            :class="input"
          ></textarea>
        </label>
        <p class="text-xs text-slate-500 sm:col-span-2">
          The portal also needs a Role in the game's namespace that lets it read and scale this
          Deployment (see the README).
        </p>
        <button
          type="submit"
          class="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white sm:col-span-2"
        >
          Add game
        </button>
      </form>

      <div class="space-y-4">
        <form
          v-for="g in games"
          :key="g.slug"
          class="grid gap-3 rounded-2xl bg-white p-4 ring-1 ring-slate-200 sm:grid-cols-2"
          @submit.prevent="saveGame(g.slug)"
        >
          <h2 class="font-semibold sm:col-span-2">
            {{ g.display_name }} <span class="font-normal text-slate-500">· {{ g.slug }}</span>
          </h2>
          <template v-if="drafts[g.slug]">
            <label :class="label"
              >Name<input v-model="drafts[g.slug].display_name" :class="input"
            /></label>
            <label :class="label"
              >How to connect<input v-model="drafts[g.slug].connect_info" :class="input"
            /></label>
            <label :class="label"
              >Namespace<input v-model="drafts[g.slug].namespace" :class="input"
            /></label>
            <label :class="label"
              >Deployment<input v-model="drafts[g.slug].deployment" :class="input"
            /></label>
            <label :class="label"
              >Typical start (minutes)<input
                v-model="drafts[g.slug].typical_start_minutes"
                type="number"
                min="1"
                max="120"
                :class="input"
            /></label>
            <label :class="label" class="sm:col-span-2"
              >Who can manage it (emails, one per line)<textarea
                v-model="drafts[g.slug].managers"
                rows="4"
                :class="input"
              ></textarea>
            </label>
            <button
              type="submit"
              class="rounded-lg bg-emerald-600 px-3 py-2 text-sm font-semibold text-white sm:col-span-2"
            >
              Save
            </button>
          </template>
        </form>
      </div>
    </section>

    <section>
      <h2 class="mb-2 text-lg font-bold">People who have signed in</h2>
      <ul class="divide-y divide-slate-100 rounded-2xl bg-white ring-1 ring-slate-200">
        <li v-for="u in users" :key="u.email" class="flex flex-wrap gap-x-3 px-4 py-2 text-sm">
          <span class="font-medium">{{ u.email }}</span>
          <span class="text-slate-500">{{ u.name }}</span>
          <span class="ml-auto text-slate-400">last {{ when(u.last_login_at) }}</span>
        </li>
        <li v-if="!users.length" class="px-4 py-2 text-sm text-slate-500">Nobody yet.</li>
      </ul>
    </section>

    <section>
      <h2 class="mb-2 text-lg font-bold">Audit log</h2>
      <ul class="divide-y divide-slate-100 rounded-2xl bg-white ring-1 ring-slate-200">
        <li v-for="a in audit" :key="a.id" class="px-4 py-2 text-sm">
          <div class="flex flex-wrap gap-x-2">
            <span class="text-slate-400">{{ when(a.at) }}</span>
            <span class="font-medium">{{ a.actor }}</span>
            <span>{{ a.action.replaceAll('_', ' ') }}</span>
            <span v-if="a.game" class="text-slate-600">· {{ a.game }}</span>
          </div>
          <div v-if="a.from || a.to" class="text-slate-600">
            {{ a.from ?? '—' }} → {{ a.to ?? '—' }}
          </div>
          <div v-if="a.detail" class="text-xs text-slate-500">{{ a.detail }}</div>
        </li>
        <li v-if="!audit.length" class="px-4 py-2 text-sm text-slate-500">No entries.</li>
      </ul>
    </section>
  </main>
</template>
