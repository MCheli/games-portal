<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import TopBar from '@/components/TopBar.vue'
import { api } from '@/api/client'
import { formatAgo, formatEastern } from '@/lib/time'

const games = ref([])
const audit = ref([])
const users = ref([])
const issueReports = ref([])
const error = ref('')
const saved = ref('')
const inviteProblems = ref([])
const resending = ref('')
const drafts = reactive({})
const blank = () => ({
  slug: '',
  display_name: '',
  namespace: '',
  deployment: '',
  connect_info: '',
  join_steps: '',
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
    join_steps: g.join_steps,
    typical_start_minutes: g.typical_start_minutes,
    managers: g.managers.join('\n'),
  }
}

async function load() {
  try {
    const [g, a, u, r] = await Promise.all([
      api.get('/admin/games'),
      api.get('/admin/audit?limit=200'),
      api.get('/admin/users'),
      api.get('/admin/reports'),
    ])
    games.value = g
    audit.value = a
    users.value = u
    issueReports.value = r
    g.forEach(draftFor)
    error.value = ''
  } catch (e) {
    error.value = e.message
  }
}

// What happened to the invite emails a save sent: one line per address.
function inviteLines(invites = []) {
  const sent = invites.filter((i) => i.status === 'sent').map((i) => i.email)
  const problems = invites
    .filter((i) => i.status !== 'sent')
    .map((i) => `Invite email to ${i.email} couldn't be sent: ${i.detail || i.status}`)
  return { sent: sent.length ? ` Invite emailed to ${sent.join(', ')}.` : '', problems }
}

// Which request is running ('add' or a game's slug), and where its result shows: next to that
// game's Save button, or at the top of the page ('top').
const busy = ref('')
const noteAt = ref('top')

async function run(fn, message, where = 'top') {
  saved.value = ''
  error.value = ''
  inviteProblems.value = []
  noteAt.value = where
  busy.value = where
  try {
    const invites = await fn()
    const lines = inviteLines(invites)
    error.value = ''
    saved.value = message + lines.sent
    inviteProblems.value = lines.problems
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = ''
  }
}

function resendInvite(g, email) {
  resending.value = `${g.slug}|${email}`
  return run(async () => [
    await api.post(`/admin/games/${g.slug}/managers/invite`, { email }),
  ], `Resent the ${g.display_name} invite.`, g.slug).finally(() => {
    resending.value = ''
  })
}

function saveGame(slug) {
  const d = drafts[slug]
  const game = games.value.find((g) => g.slug === slug)
  const keep = new Set(parseEmails(d.managers).map((e) => e.toLowerCase()))
  const removed = (game?.managers ?? []).filter((m) => !keep.has(m))
  if (
    removed.length &&
    !window.confirm(
      `Remove ${removed.join(', ')} from ${d.display_name}? They won't see it or be able to turn it on any more.`,
    )
  )
    return
  return run(async () => {
    await api.patch(`/admin/games/${slug}`, {
      display_name: d.display_name,
      namespace: d.namespace,
      deployment: d.deployment,
      connect_info: d.connect_info,
      join_steps: d.join_steps,
      typical_start_minutes: Number(d.typical_start_minutes),
    })
    const r = await api.put(`/admin/games/${slug}/managers`, { emails: parseEmails(d.managers) })
    return r.invites
  }, `Saved ${d.display_name}.`, slug)
}

function addGame() {
  return run(async () => {
    const r = await api.post('/admin/games', {
      ...newGame,
      typical_start_minutes: Number(newGame.typical_start_minutes),
      managers: parseEmails(newGame.managers),
    })
    Object.assign(newGame, blank())
    showAdd.value = false
    return r.invites
  }, 'Game added. It starts off.', 'add')
}

// "Dec 19, 7:01 PM EST · 3h ago" (Eastern time).
const when = (iso) => (iso ? `${formatEastern(iso)} · ${formatAgo(iso)}` : 'never')
// Audit values like "on_until" in plain words.
const words = (v) => (v == null ? '—' : String(v).replaceAll('_', ' '))

const route = useRoute()
// "All settings for this game" on a card links to /admin#game-<slug>.
onMounted(async () => {
  await load()
  if (route?.hash) {
    await nextTick()
    document.getElementById(route.hash.slice(1))?.scrollIntoView({ block: 'start' })
  }
})

const input = 'field'
const label = 'block label-pixel'
</script>

<template>
  <TopBar />
  <main class="mx-auto max-w-3xl space-y-6 px-4 py-5">
    <template v-if="noteAt === 'top' || noteAt === 'add'">
    <p v-if="error" class="notice notice--error" role="alert">{{ error }}</p>
    <p v-if="saved" class="notice notice--ok" role="status" data-test="admin-saved">{{ saved }}</p>
    <p
      v-for="p in inviteProblems"
      :key="p"
      class="notice notice--error"
      data-test="invite-problem"
    >
      {{ p }}
    </p>
    </template>

    <section>
      <div class="mb-3 flex items-center justify-between">
        <h1 class="neon-title text-sm">Games</h1>
        <button
          type="button"
          class="arcade-btn arcade-btn--cyan arcade-btn--sm"
          @click="showAdd = !showAdd"
        >
          {{ showAdd ? 'Cancel' : 'Add a game' }}
        </button>
      </div>

      <form
        v-if="showAdd"
        class="mb-4 grid gap-3 panel p-4 sm:grid-cols-2"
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
          >Join address (host:port)<input
            v-model="newGame.connect_info"
            :class="input"
            placeholder="game.example.com:25565"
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
          >How to join (steps)<textarea v-model="newGame.join_steps" rows="4" :class="input"></textarea>
          <span class="mt-1 block text-xs tracking-normal normal-case text-muted" style="font-family: var(--font-sans)"
            >One step per line. {address}, {host} and {port} are filled in from the join address.
            Only the game's managers see these.</span
          >
        </label>
        <label :class="label" class="sm:col-span-2"
          >Manager emails (one per line)<textarea
            v-model="newGame.managers"
            rows="3"
            :class="input"
          ></textarea>
        </label>
        <p class="text-xs text-muted sm:col-span-2">
          The portal also needs a Role in the game's namespace that lets it read and scale this
          Deployment (see the README).
        </p>
        <button type="submit" class="arcade-btn sm:col-span-2" :disabled="!!busy">
          {{ busy === 'add' ? 'Adding…' : 'Add game' }}
        </button>
      </form>

      <div class="space-y-4">
        <form
          v-for="g in games"
          :id="`game-${g.slug}`"
          :key="g.slug"
          class="grid scroll-mt-20 gap-3 panel p-4 sm:grid-cols-2"
          @submit.prevent="saveGame(g.slug)"
        >
          <h2 class="pixel text-xs text-white sm:col-span-2">
            {{ g.display_name }} <span class="font-normal text-muted">· {{ g.slug }}</span>
          </h2>
          <template v-if="drafts[g.slug]">
            <label :class="label"
              >Name<input v-model="drafts[g.slug].display_name" :class="input"
            /></label>
            <label :class="label"
              >Join address (host:port)<input v-model="drafts[g.slug].connect_info" :class="input"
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
              >How to join (steps)<textarea
                v-model="drafts[g.slug].join_steps"
                rows="5"
                :class="input"
              ></textarea>
              <span class="mt-1 block text-xs tracking-normal normal-case text-muted" style="font-family: var(--font-sans)"
            >One step per line. {address}, {host} and {port} are filled in from the join address.
            Only the game's managers see these.</span
          >
            </label>
            <label :class="label" class="sm:col-span-2"
              >Who can run it (emails, one per line)<textarea
                v-model="drafts[g.slug].managers"
                rows="4"
                :class="input"
              ></textarea>
              <span class="mt-1 block text-xs tracking-normal normal-case text-muted" style="font-family: var(--font-sans)"
                >New addresses get an email saying they can now run this game.</span
              >
            </label>
            <ul
              v-if="g.managers.length"
              class="sm:col-span-2 divide-y divide-line text-sm"
              data-test="manager-list"
            >
              <li v-for="m in g.managers" :key="m" class="flex items-center gap-3 py-1.5">
                <span class="break-all">{{ m }}</span>
                <button
                  type="button"
                  class="arcade-btn arcade-btn--cyan arcade-btn--sm ml-auto shrink-0"
                  :disabled="!!resending"
                  data-test="resend-invite"
                  @click="resendInvite(g, m)"
                >
                  {{ resending === `${g.slug}|${m}` ? 'Sending…' : 'Resend invite' }}
                </button>
              </li>
            </ul>
            <button
              type="submit"
              class="arcade-btn sm:col-span-2"
              :disabled="!!busy"
              data-test="admin-save"
            >
              {{ busy === g.slug ? 'Saving…' : 'Save' }}
            </button>
            <div v-if="noteAt === g.slug" class="space-y-2 sm:col-span-2">
              <p v-if="error" class="notice notice--error" role="alert">{{ error }}</p>
              <p v-if="saved" class="notice notice--ok" role="status" data-test="admin-saved">
                {{ saved }}
              </p>
              <p
                v-for="p in inviteProblems"
                :key="p"
                class="notice notice--error"
                data-test="invite-problem"
              >
                {{ p }}
              </p>
            </div>
          </template>
        </form>
      </div>
    </section>

    <section>
      <h2 class="pixel mb-3 text-xs text-neon-cyan">Issue reports</h2>
      <ul class="panel divide-y divide-line" data-test="admin-reports">
        <li v-for="r in issueReports" :key="r.id" class="px-4 py-3 text-sm">
          <div class="flex flex-wrap gap-x-2">
            <span class="text-muted">#{{ r.id }} · {{ when(r.created_at) }}</span>
            <span class="font-medium">{{ r.reporter_email }}</span>
            <span v-if="r.game" class="text-muted">· {{ r.game }}</span>
            <span class="ml-auto text-xs text-muted"
              >email {{ r.email_status.replaceAll('_', ' ') }}<template v-if="r.dispatch_status">
                · agent {{ r.dispatch_status.replaceAll('_', ' ') }}</template
              ></span
            >
          </div>
          <p class="mt-1 whitespace-pre-wrap break-words text-text/90">{{ r.text }}</p>
          <div v-if="r.finding" class="mt-2 border-l-2 border-neon-cyan pl-3" data-test="report-finding">
            <p class="text-xs text-muted">Agent finding · {{ when(r.finding_at) }}</p>
            <p class="mt-1 whitespace-pre-wrap break-words text-text/90">{{ r.finding }}</p>
          </div>
          <p
            v-else-if="r.dispatch_status === 'dispatched'"
            class="mt-2 text-xs text-muted"
            data-test="report-finding-pending"
          >
            Agent investigating; its finding shows here when it finishes.
          </p>
        </li>
        <li v-if="!issueReports.length" class="px-4 py-2 text-sm text-muted">No reports.</li>
      </ul>
    </section>

    <section>
      <h2 class="pixel mb-3 text-xs text-neon-cyan">People who have signed in</h2>
      <ul class="panel divide-y divide-line">
        <li v-for="u in users" :key="u.email" class="flex flex-wrap gap-x-3 px-4 py-2 text-sm">
          <span class="font-medium">{{ u.email }}</span>
          <span class="text-muted">{{ u.name }}</span>
          <span class="ml-auto text-muted">last {{ when(u.last_login_at) }}</span>
        </li>
        <li v-if="!users.length" class="px-4 py-2 text-sm text-muted">Nobody yet.</li>
      </ul>
    </section>

    <section>
      <h2 class="pixel mb-3 text-xs text-neon-cyan">Audit log</h2>
      <ul class="panel divide-y divide-line">
        <li v-for="a in audit" :key="a.id" class="px-4 py-2 text-sm">
          <div class="flex flex-wrap gap-x-2">
            <span class="text-muted">{{ when(a.at) }}</span>
            <span class="font-medium">{{ a.actor }}</span>
            <span>{{ a.action.replaceAll('_', ' ') }}</span>
            <span v-if="a.game" class="text-muted">· {{ a.game }}</span>
          </div>
          <div v-if="a.from || a.to" class="text-muted">
            {{ words(a.from) }} → {{ words(a.to) }}
          </div>
          <div v-if="a.detail" class="text-xs text-muted">{{ a.detail }}</div>
        </li>
        <li v-if="!audit.length" class="px-4 py-2 text-sm text-muted">No entries.</li>
      </ul>
    </section>
  </main>
</template>
