<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useSessionStore } from '@/stores/session'

const route = useRoute()
const session = useSessionStore()
const ERRORS = {
  google: 'Google sign-in did not finish. Please try again.',
  unverified: 'That Google account has no verified email address.',
}
const error = computed(() => ERRORS[route.query.error] ?? '')
// After "Use another account", Google shows its account chooser instead of reusing the last one.
const signInHref = computed(
  () => '/api/auth/google/login' + (route.query.choose === '1' ? '?choose=1' : ''),
)

const TICKER =
  '* ARK: SURVIVAL ASCENDED * MINECRAFT * PICK A GAME * POWER IT ON * PLAY WITH FRIENDS * IT SWITCHES ITSELF OFF WHEN TIME RUNS OUT '
const STEPS = [
  { n: '1', title: 'Sign in', text: 'With the Google account Mark added to a game.' },
  { n: '2', title: 'Power on', text: 'Turn a server on for a few hours, a day or longer.' },
  { n: '3', title: 'Play', text: 'Copy the address into the game and join your friends.' },
]
</script>

<template>
  <main class="grid min-h-[calc(100dvh-3.5rem)] lg:grid-cols-[1.15fr_1fr]">
    <!-- Attract mode -->
    <section
      class="relative isolate flex min-h-[25rem] flex-col justify-between overflow-hidden border-b-2 border-neon-pink/40 px-6 pt-8 pb-6 sm:px-10 lg:min-h-0 lg:border-r-2 lg:border-b-0"
      style="padding-top: max(2rem, env(safe-area-inset-top))"
    >
      <div class="horizon -z-10" aria-hidden="true">
        <div class="stars"></div>
        <div class="horizon-sun"></div>
        <div class="horizon-grid"></div>
      </div>

      <div class="flex items-center gap-3">
        <img src="/favicon.svg" alt="" class="h-9 w-9" />
        <span class="pixel text-xs text-neon-cyan">games.markcheli.com</span>
      </div>

      <div class="mt-8 max-w-xl">
        <p class="label-pixel neon-text-lime">Mark's arcade · now loading</p>
        <h1 class="neon-title mt-4 text-[1.65rem] sm:text-4xl lg:text-[2.6rem]">
          GAME<br />SERVERS
        </h1>
        <p class="mt-5 max-w-md text-base text-text [text-shadow:0_1px_8px_rgb(0_0_0/0.9)] sm:text-lg">
          Power up a world when you want to play. It turns itself off when your time runs out,
          so the server isn't running all day for nobody.
        </p>
      </div>

      <div class="mt-8 space-y-4">
        <p class="pixel blink text-center text-xs text-neon-amber sm:text-left" aria-hidden="true">
          INSERT COIN · PRESS START
        </p>
        <div class="ticker pixel rounded-md border border-line bg-ink/70 py-2 text-[0.625rem] text-neon-cyan">
          <span>{{ TICKER }}</span><span aria-hidden="true">{{ TICKER }}</span>
        </div>
      </div>
    </section>

    <!-- Player 1 -->
    <section class="flex flex-col justify-center px-6 py-10 sm:px-10">
      <div class="mx-auto w-full max-w-sm">
        <p class="label-pixel">Player 1</p>
        <h2 class="pixel mt-3 text-lg text-white">Sign in</h2>
        <p class="mt-2 text-sm text-muted">
          Friends of Mark only: you'll see the games he has shared with your email.
        </p>

        <p v-if="error" class="notice notice--error mt-5" role="alert">{{ error }}</p>

        <a
          v-if="session.googleConfigured"
:href="signInHref"
          class="arcade-btn mt-6 w-full text-xs"
          data-test="google-sign-in"
        >
          <svg aria-hidden="true" viewBox="0 0 24 24" class="h-5 w-5 shrink-0">
            <path
              fill="currentColor"
              d="M21.6 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.4a4.6 4.6 0 0 1-2 3v2.5h3.2c1.9-1.7 3-4.3 3-7.3zM12 22c2.7 0 5-.9 6.6-2.4l-3.2-2.5c-.9.6-2 1-3.4 1-2.6 0-4.8-1.8-5.6-4.1H3.1v2.6A10 10 0 0 0 12 22zM6.4 14c-.2-.6-.3-1.3-.3-2s.1-1.4.3-2V7.4H3.1a10 10 0 0 0 0 9.2L6.4 14zM12 6c1.5 0 2.8.5 3.8 1.5l2.9-2.9A10 10 0 0 0 3.1 7.4L6.4 10C7.2 7.8 9.4 6 12 6z"
            />
          </svg>
          Sign in with Google
        </a>
        <p v-else class="notice notice--error mt-6">Google sign-in isn't set up on this server.</p>

        <ol class="mt-10 space-y-3">
          <li v-for="s in STEPS" :key="s.n" class="panel flex items-start gap-4 p-4">
            <span
              class="pixel grid h-9 w-9 shrink-0 place-items-center rounded-md border-2 border-neon-pink text-sm text-neon-pink"
              >{{ s.n }}</span
            >
            <div>
              <p class="pixel text-[0.6875rem] text-white uppercase">{{ s.title }}</p>
              <p class="mt-1.5 text-sm text-muted">{{ s.text }}</p>
            </div>
          </li>
        </ol>
      </div>
    </section>
  </main>
</template>
