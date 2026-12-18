<template>
  <main class="mx-auto max-w-2xl px-6 py-10 text-text">
    <h1 class="neon-title text-lg">Privacy policy</h1>
    <p class="mt-1 text-sm text-muted">Mark's Games (games.markcheli.com). Last updated 18 December 2026.</p>

    <div class="mt-6 space-y-4 leading-relaxed">
      <p>
        Mark's Games is a small private site that Mark runs at home so he and his friends can turn
        game servers on and off.
      </p>

      <h2 class="pixel pt-4 text-xs text-neon-cyan">What it gets from Google</h2>
      <p>
        When you sign in with Google, the site receives your name, email address, profile picture
        and Google account ID. It uses only your email address to decide which games you may
        manage. It does not keep your profile picture.
      </p>

      <h2 class="pixel pt-4 text-xs text-neon-cyan">What it keeps</h2>
      <ul class="list-disc space-y-1 pl-6">
        <li>
          Your email address, your name, your Google account ID, and when you first and last
          signed in.
        </li>
        <li>
          The lists of email addresses that may manage each game. Mark adds these, so your email
          can be on a list before you ever sign in.
        </li>
        <li>
          A log of what happened to each game and who did it: which games were turned on or off
          and when, timers set or ended, and changes to the manager lists.
        </li>
        <li>
          Issue reports you send with "Report an issue": what you wrote, which game it is about,
          your email address and when. Each report is emailed to Mark.
        </li>
        <li>
          The server's ordinary request logs (your IP address and the pages you open), kept in
          Mark's home server logs.
        </li>
      </ul>
      <p>
        Two cookies are used: one keeps you signed in, and one keeps the sign-in with Google
        secure while it happens. There are no ads or trackers.
      </p>
      <p>
        The site is reached through Cloudflare, which adds its small Web Analytics script to each
        page. It tells Mark's Cloudflare account which pages were opened and how fast they loaded,
        and sets no cookies. Mark sees only totals, not who opened which page.
      </p>

      <h2 class="pixel pt-4 text-xs text-neon-cyan">Who sees it</h2>
      <p>
        Only Mark. The data lives on Mark's own server and in his backups. Nothing is sold. Issue
        reports reach Mark by email, so they pass through his email provider. If Mark chooses to
        have an AI assistant (Anthropic's Claude) look into a report, the report and your email
        address are given to it for that investigation.
      </p>

      <h2 class="pixel pt-4 text-xs text-neon-cyan">Removing your data</h2>
      <p>Ask Mark and he will remove your data.</p>
    </div>

    <RouterLink to="/" class="mt-8 inline-block text-sm text-muted underline hover:text-neon-cyan">
      Back to the games
    </RouterLink>
  </main>
</template>
