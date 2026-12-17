<template>
  <RouterView />
  <footer
    class="py-5 text-center text-xs text-muted"
    style="padding-bottom: max(1.25rem, env(safe-area-inset-bottom))"
  >
    <RouterLink to="/privacy" class="underline decoration-neon-pink/60 hover:text-neon-cyan"
      >Privacy policy</RouterLink
    >
  </footer>
</template>
