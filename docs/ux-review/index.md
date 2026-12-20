# UX review, 19-20 December 2026: before and after

Screenshots of every page and state of games.markcheli.com at 1440 px (desktop) and 390 px (phone).

How they were taken: the app ran locally from this repo (API + Vite) against a throwaway Postgres, with the tests' fake Kubernetes client serving realistic game logs. Sessions were minted for a test admin (`mark@example.com`), a test manager of Minecraft (`friend@example.com`) and a signed-in stranger. The people, times and audit rows are fixture data; the audit list's order comes from how the fixture was seeded. **before/** is main at 22d905a (before the invite email and this work). **after/** is main at 4105527. `live-*` are the public pages of the real site, before and after the deploy.

Changes: [log viewer, #16](https://github.com/MCheli/games-portal/pull/16) · [who can run this, #17](https://github.com/MCheli/games-portal/pull/17) · [card feedback, start progress, Eastern times, titles, admin save states, #19](https://github.com/MCheli/games-portal/pull/19).

## Pairs

| State | Before | After | What changed |
|---|---|---|---|
| Sign-in page, signed out (desktop) | [before](before/01-login-desktop.png) | [after](after/01-login-desktop.png) | Tab title is now "Sign in · Game servers" (was "Games"). Otherwise unchanged. |
| Sign-in page, signed out (phone) | [before](before/01-login-phone.png) | [after](after/01-login-phone.png) | 〃 |
| Sign-in page after a failed Google sign-in (desktop) | [before](before/02-login-error-desktop.png) | [after](after/02-login-error-desktop.png) | Title only. |
| Sign-in page after a failed Google sign-in (phone) | [before](before/02-login-error-phone.png) | [after](after/02-login-error-phone.png) | 〃 |
| Privacy policy (desktop) | [before](before/03-privacy-desktop.png) | [after](after/03-privacy-desktop.png) | Title only. |
| Privacy policy (phone) | [before](before/03-privacy-phone.png) | [after](after/03-privacy-phone.png) | 〃 |
| Home as admin: ARK running on a timer, Minecraft off (desktop) | [before](before/04-home-admin-running-and-off-desktop.png) | [after](after/04-home-admin-running-and-off-desktop.png) | New "Who can run this (N people)" toggle on each card; "Timer set by … · 1h ago" under the plan; end time in Eastern ("Sat, 11:41 PM EST"). |
| Home as admin: ARK running on a timer, Minecraft off (phone) | [before](before/04-home-admin-running-and-off-phone.png) | [after](after/04-home-admin-running-and-off-phone.png) | 〃 |
| ARK's server log open (desktop) | [before](before/05-home-admin-log-open-desktop.png) | [after](after/05-home-admin-log-open-desktop.png) | Taller, resizable log with Pause, Wrap, Copy and Full screen in its toolbar. |
| ARK's server log open (phone) | [before](before/05-home-admin-log-open-phone.png) | [after](after/05-home-admin-log-open-phone.png) | 〃 |
| Admin page (desktop) | [before](before/06-admin-page-desktop.png) | [after](after/06-admin-page-desktop.png) | "Who can run it" label; times as "Dec 19, 7:01 PM EST · 3h ago"; audit values in plain words; Save disables and reads Saving… while running, and the result shows next to that game (not shown: needs a click). The invite list and Resend buttons come from the invite-email PR. |
| Admin page (phone) | [before](before/06-admin-page-phone.png) | [after](after/06-admin-page-phone.png) | 〃 |
| Report an issue dialog (desktop) | [before](before/07-report-dialog-desktop.png) | [after](after/07-report-dialog-desktop.png) | Unchanged (already had busy, error and done states). |
| Report an issue dialog (phone) | [before](before/07-report-dialog-phone.png) | [after](after/07-report-dialog-phone.png) | 〃 |
| Signed in, but no game shared yet (desktop) | [before](before/08-home-no-access-desktop.png) | [after](after/08-home-no-access-desktop.png) | "Use another account" button: signs out and opens Google's account chooser. |
| Signed in, but no game shared yet (phone) | [before](before/08-home-no-access-phone.png) | [after](after/08-home-no-access-phone.png) | 〃 |
| Home as a manager, Minecraft off (desktop) | [before](before/09-home-manager-off-desktop.png) | [after](after/09-home-manager-off-desktop.png) | "Turned off automatically when its time ran out · 1d ago". |
| Home as a manager, Minecraft off (phone) | [before](before/09-home-manager-off-phone.png) | [after](after/09-home-manager-off-phone.png) | 〃 |
| Custom hours form (desktop) | [before](before/10-custom-hours-desktop.png) | [after](after/10-custom-hours-desktop.png) | The form says what it does ("Turn on for"). |
| Custom hours form (phone) | [before](before/10-custom-hours-phone.png) | [after](after/10-custom-hours-phone.png) | 〃 |
| ARK starting, Minecraft always on (desktop) | [before](before/11-home-admin-starting-and-always-on-desktop.png) | [after](after/11-home-admin-starting-and-always-on-desktop.png) | "Started 3 min ago · Usually ready in about 10 minutes"; who set each plan and when. |
| ARK starting, Minecraft always on (phone) | [before](before/11-home-admin-starting-and-always-on-phone.png) | [after](after/11-home-admin-starting-and-always-on-phone.png) | 〃 |
| Manager, Minecraft running, long log open (desktop) | [before](before/12-home-manager-running-log-open-desktop.png) | [after](after/12-home-manager-running-log-open-desktop.png) | Bigger log box and toolbar; long lines wrap (toggle to scroll sideways). |
| Manager, Minecraft running, long log open (phone) | [before](before/12-home-manager-running-log-open-phone.png) | [after](after/12-home-manager-running-log-open-phone.png) | 〃 |
| Investigate page opened without its link token (desktop) | [before](before/13-investigate-no-token-desktop.png) | [after](after/13-investigate-no-token-desktop.png) | Title only (the page itself is being changed by draft PR #13). |
| Investigate page opened without its link token (phone) | [before](before/13-investigate-no-token-phone.png) | [after](after/13-investigate-no-token-phone.png) | 〃 |
| Live site, sign-in page (desktop) | [before](before/live-login-desktop.png) | [after](after/live-login-desktop.png) | Live after the deploy: title "Sign in · Game servers". |
| Live site, sign-in page (phone) | [before](before/live-login-phone.png) | [after](after/live-login-phone.png) | 〃 |
| Live site, privacy page (desktop) | [before](before/live-privacy-desktop.png) | [after](after/live-privacy-desktop.png) | Live after the deploy: title "Privacy policy · Game servers". |
| Live site, privacy page (phone) | [before](before/live-privacy-phone.png) | [after](after/live-privacy-phone.png) | 〃 |

## New states (after only)

| State | Desktop | Phone |
|---|---|---|
| Log in full screen with wrap off: one line per row, scrolls sideways; Escape or Close returns. | [desktop](after/14-log-fullscreen-no-wrap-desktop.png) | [phone](after/14-log-fullscreen-no-wrap-phone.png) |
| Scrolled up to read: the log pauses (amber PAUSED, Resume); lines stay still. | [desktop](after/15-log-paused-desktop.png) | [phone](after/15-log-paused-phone.png) |
| "Who can run this" opened on both cards: each person with last sign-in, Resend invite, Remove (asks first), Add field, link to the game's admin settings. | [desktop](after/16-people-open-desktop.png) | [phone](after/16-people-open-phone.png) |
| After pressing 6h: the note on the card ("Added 6h." / "Turning on for 6h…"); errors show here too, as alerts. | [desktop](after/17-action-result-desktop.png) | [phone](after/17-action-result-phone.png) |
| Custom hours with 900: explains the 0.25-720 range instead of silently doing nothing. | [desktop](after/18-custom-hours-error-desktop.png) | [phone](after/18-custom-hours-error-phone.png) |

## Follow-up, 20 Dec: who changed it shows a first name

Mark's decision on design choice 1 ([#20](https://github.com/MCheli/games-portal/pull/20), main ab247d6). The "Timer set by …" line shows the person's first name from Google (or the part of the address before the @), never the full address. Non-admin browsers no longer receive other people's addresses; admins see the address when they hover the line. Same fixture, with Jake (Google name "Jake Jones") having set ARK's timer.

| State | Before | Desktop | Phone |
|---|---|---|---|
| A manager's view of a timer someone else set | `after/04-home-admin-running-and-off-desktop.png` showed "Timer set by jake@example.com" | [desktop](after/19-who-changed-it-manager-view-desktop.png) | [phone](after/19-who-changed-it-manager-view-phone.png) |
| Admin's view (name on the line, address on hover) | the same | [desktop](after/19-who-changed-it-admin-view-desktop.png) | [phone](after/19-who-changed-it-admin-view-phone.png) |

## Follow-up, 20 Dec: invite messages instead of invite email

Mark: "Let's drop the direct email and instead have it give us a message that we can then just send." ([#21](https://github.com/MCheli/games-portal/pull/21), main a2ce1ec.) The site no longer emails invites. Each person's row has **Invite message** (replacing "Resend invite"), and adding someone shows theirs right away, with **Copy message**. The text names every game that address can run. Fixture data; locally the link reads `http://localhost:5173`, and on the live site it is https://games.markcheli.com.

| State | Desktop | Phone |
|---|---|---|
| Invite message open in a card's "Who can run this" panel | [desktop](after/20-invite-message-card-desktop.png) | [phone](after/20-invite-message-card-phone.png) |
| Invite message open on the admin page | [desktop](after/21-invite-message-admin-page-desktop.png) | [phone](after/21-invite-message-admin-page-phone.png) |
