# Games portal (games.markcheli.com)

A small website where Mark and invited friends sign in with Google and turn the game servers
on the R630 (ARK: Survival Ascended, Minecraft, more later) on and off, so a game that nobody
is playing doesn't hold 12 GB of RAM and a CPU core all day.

- **Who sees what.** Anyone with a verified Google account can sign in. Super admins (emails in
  `GAMES_SUPER_ADMINS`) see and manage every game, add games, edit each game's list of manager
  emails, and read the audit log. A manager of a game (their email is on its list) sees that
  game and can use every button, "always on" included. Everyone else sees an "ask Mark for
  access" page.
- **Buttons.** Turn on for 6 hours, 1 day, 3 days or a custom number of hours; extend a running
  window; keep it always on; turn it off after a set time; turn it off now.
- **No game-state detection.** The portal only scales the game's Deployment between 0 and 1
  replicas and shows what the Deployment reports: Off, Starting, Running or Stopping.
- **Reconciler.** A loop in the app (every 60 s, and right away after any button) ends expired
  windows and scales each Deployment to match. All state is in Postgres, so it is idempotent
  and survives restarts; a timer that ran out while the portal was down is enforced on the
  first pass. Every scale (and every button press, admin edit and expired window) goes to the
  audit log.
- **Privacy policy.** `/privacy` is open to everyone, signed in or not (the Google consent
  screen links to it), and every page's footer links to it. Keep it in step with what the
  `users`, `game_managers`, `desired_states` and `audit_log` tables and the access log keep.
- **Look.** A retro arcade theme (Dec 17 2026): neon cabinets coloured by status, pulsing
  status LEDs, a CRT "power on" when a game starts, scanlines, and an attract-mode sign-in page.
  Pure CSS (`frontend/src/assets/main.css`); every animation stops under
  `prefers-reduced-motion`. Fonts are self-hosted from `@fontsource/press-start-2p` and
  `@fontsource/vt323` (SIL Open Font License 1.1; the licence texts ship at `/fonts/`).
  No game art, logos or characters: game names are plain text.
- **How to join.** Each game card shows a "How to join" panel to the game's managers (and
  super admins) only: the join address with a copy button, the port, and numbered steps. Both
  come from the admin page: the join address (`connect_info`, `host:port`) and the steps
  (`join_steps`, one per line, with `{address}`, `{host}` and `{port}` filled in). Migration
  0002 prefilled ARK (`ark.markcheli.com:7777`, session "Cheli's Ark Server", password from
  Mark) and Minecraft Java (`minecraft.markcheli.com:25565`), checked against Cloudflare DNS
  (DNS-only records), the UniFi port forwards and the k3s hostPorts on Dec 17 2026. The
  public `/api/status` never includes them.
- **Server log.** Each card shows the game's phase in plain words (starting, downloading
  updates, loading the world, ready to join, saving and stopping, stopped, crashed) and a "Show
  server log" terminal with the last 100 lines, refreshed every 4 s while open. Managers of
  that game and super admins only (`GET /api/games/<slug>/logs`, 60 requests a minute per
  user and 300 overall, a 3 s cache per game). Lines are filtered on the server
  (`app/services/gamelog.py`): anything mentioning passwords, tokens, secrets, RCON, admin or
  console commands, and ARK's start parameters is dropped; IP addresses, emails, player
  UUIDs and token-like strings are redacted; download progress bars collapse to one line.
  The page shows every line as plain text.
- **Report an issue.** Any signed-in user can send a short report (10 to 2,000 characters,
  optionally about one of their games): 3 an hour and 10 a day per person, 20 an hour overall.
  It is stored (`issue_reports`), listed on the admin page, and emailed to
  `GAMES_REPORT_EMAIL_TO` over SMTP (plain text and simple HTML; subject "Games portal issue:
  ..."; the report quoted and escaped as untrusted text) with an **Investigate with an agent**
  button. That button opens `/investigate?token=...`: a token signed with the app's secret for
  that one purpose, naming one report and its one-time nonce, valid for
  `GAMES_INVESTIGATE_TOKEN_HOURS` (72). The page needs a super admin's own session and only
  reads; starting the investigation is a POST with a CSRF token bound to that admin and that
  report, a same-origin check, and an atomic single use. A friend who has the link can do
  nothing with it. The portal then asks the Session dispatch bus (`GAMES_DISPATCH_URL`,
  bearer `GAMES_DISPATCH_TOKEN`) for a look-only investigation whose brief fences the report as
  untrusted data; while those aren't set, the confirm is recorded and the brief is shown for
  Mark to start by hand.
- **Monitoring.** `/api/status/<slug>` answers 200 when the game is where it should be (or on its
  way) and 503 otherwise, for Uptime Kuma.

The stack is the house pattern of the Tasks app and cookbook: FastAPI with Authlib Google
OAuth, JWT session cookies, SQLAlchemy + Alembic on Postgres, uv; Vue 3 + Vite + Pinia +
Tailwind 4 with pnpm; one container serving `/api` and the built frontend.

## Image

`ghcr.io/mcheli/games-portal` (private, like this repo). CI pushes `:latest` and `:<short sha>`
from `main` after the backend, frontend and docker jobs pass, and `:<version>` from `v*` tags.
The cluster pulls it with the shared `ghcr-pull` secret (homelab-k8s
`apps/external-secrets-stores/ghcr-pull.yaml`; the app's namespace has to be added to its list)
and `imagePullSecrets: [{name: ghcr-pull}]`, like the other private `ghcr.io/mcheli/*` images.

The container runs migrations, then `uvicorn` on port 8000 as uid 1000. Liveness:
`GET /api/health`.

## Configuration

All settings are environment variables with the `GAMES_` prefix. Secrets go in the
deployment's Secret, never in this repo.

| Variable | Default | What |
|---|---|---|
| `GAMES_ENV` | `development` | `production` refuses to start with the public defaults below |
| `GAMES_DATABASE_URL` | local dev URL | `postgresql+asyncpg://user:password@host:5432/db` |
| `GAMES_JWT_SECRET` | dev value | signs session cookies; `openssl rand -hex 32` (32+ characters in production) |
| `GAMES_JWT_EXPIRE_DAYS` | `30` | session length (renewed by use) |
| `GAMES_COOKIE_SECURE` | `false` | `true` in production (cookie becomes `__Host-session`) |
| `GAMES_SUPER_ADMINS` | empty | comma-separated emails with full control, e.g. `admin@example.com` (production refuses an empty list) |
| `GAMES_GOOGLE_CLIENT_ID` | empty | Google OAuth web client |
| `GAMES_GOOGLE_CLIENT_SECRET` | empty | its secret |
| `GAMES_GOOGLE_REDIRECT_URI` | derived | `https://games.markcheli.com/api/auth/google/callback` |
| `GAMES_ALLOWED_ORIGINS` | localhost | CORS origins with credentials; production: `https://games.markcheli.com` |
| `GAMES_ENABLE_DOCS` | on except production | Swagger UI at `/api/docs` |
| `GAMES_K8S_MODE` | `incluster` | `incluster` (service account), `kubeconfig` (dev against a cluster) or `disabled` |
| `GAMES_K8S_TIMEOUT_SECONDS` | `10` | per Kubernetes API call |
| `GAMES_RECONCILER_ENABLED` | `true` | run the loop in this process |
| `GAMES_RECONCILE_INTERVAL_SECONDS` | `60` | time between passes |
| `GAMES_RECONCILER_DRY_RUN` | `false` | observe only: log and audit what it would scale, change nothing |
| `GAMES_STOP_GRACE_MINUTES` | `5` | how long `/api/status` tolerates a game that is still stopping |
| `GAMES_PUBLIC_URL` | `http://localhost:5173` | the site's address, for the link in report emails |
| `GAMES_REPORT_EMAIL_TO` | empty | where issue reports are emailed; empty: not emailed |
| `GAMES_SMTP_HOST`, `_PORT` | empty, `465` | SMTP server (465 implicit TLS, else STARTTLS), e.g. `smtp.gmail.com` |
| `GAMES_SMTP_USERNAME`, `_PASSWORD` | empty | SMTP login (Gmail: the address and an app password); from the Secret |
| `GAMES_SMTP_FROM` | the username | sender address |
| `GAMES_INVESTIGATE_TOKEN_HOURS` | `72` | how long an "Investigate with an agent" link works |
| `GAMES_DISPATCH_URL`, `_TOKEN` | empty | the dispatch bus route for look-only investigations; empty: show the brief instead |

Google sign-in asks only for `openid email profile`, so the consent screen needs no test-user
list; the portal's own manager lists decide who sees what.

**First deploy.** Both seeded games start **off** (Mark, Dec 16 2026), so the first pass scales
ARK and Minecraft to 0. Make sure ARK saves on stop first (its preStop RCON `saveworld` hook),
or start with `GAMES_RECONCILER_DRY_RUN=true` and watch the audit log.

## Kubernetes access (RBAC)

The portal scales one named Deployment per game with three calls:
`GET deployments/<name>`, `GET deployments/<name>/scale` and `PATCH deployments/<name>/scale`
(replicas 0 or 1; the client refuses anything else). For the log panel it also lists the
game's pods (with the Deployment's own label selector) and reads a capped tail of the pod's
log, in the game's namespace only. It never execs, attaches or reads Secrets.

Give its ServiceAccount (here `games-portal` in namespace `games-portal`) one Role and
RoleBinding **in each game's namespace**:

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: games-portal-scaler
  namespace: asa            # the game's namespace
rules:
  - apiGroups: ["apps"]
    resources: ["deployments"]
    resourceNames: ["asa"]  # the game's Deployment
    verbs: ["get"]
  - apiGroups: ["apps"]
    resources: ["deployments/scale"]
    resourceNames: ["asa"]
    verbs: ["get", "patch", "update"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: games-portal-scaler
  namespace: asa
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: games-portal-scaler
subjects:
  - kind: ServiceAccount
    name: games-portal
    namespace: games-portal
```

The same again with `namespace: minecraft` and `resourceNames: ["minecraft"]`. For the log
panel, one more Role per game namespace (`list` on `pods`, `get` on `pods/log`; RBAC can't
pin random pod names, so keep the namespace to the game's own pods), as homelab-k8s
`apps/games-portal/rbac.yaml` `games-portal-log-reader`. Without it the panel says it can't
read the log and the phase falls back to the Deployment's status. The pod needs
`automountServiceAccountToken: true` (or a projected token) for in-cluster config. The game's
Argo app must ignore `spec.replicas` (ARK and Minecraft already do), or Argo would scale it
back. A new game added on the admin page needs its own Role and RoleBinding before the portal
can see or scale it; until then its status shows Unknown and `/api/status` answers 503.

## API

| Method and path | Who | What |
|---|---|---|
| `GET /api/health` | anyone | liveness |
| `GET /api/status/{slug}` | anyone | 200 healthy / 503 not, JSON body (`healthy`, `reason`, `desired`, `actual`, replicas) |
| `GET /api/auth/google/login`, `/callback` | anyone | Google sign-in |
| `POST /api/auth/logout` | signed in | sign out everywhere |
| `GET /api/me` | signed in | email, name, `is_super_admin` |
| `GET /api/games`, `/api/games/{slug}` | manager / admin | games with desired state, live status, time left |
| `GET /api/games/{slug}/logs` | manager / admin | phase in plain words and the last 100 filtered lines (rate-limited) |
| `POST /api/games/{slug}/actions` | manager / admin | `{"action": "on_for"\|"extend"\|"off_after", "hours": 6}` or `{"action": "always_on"\|"off_now"}` |
| `GET/POST /api/admin/games`, `PATCH /api/admin/games/{slug}` | super admin | list, add, edit games |
| `PUT /api/admin/games/{slug}/managers` | super admin | `{"emails": [...]}` |
| `GET /api/admin/audit?game=&limit=` | super admin | audit log, newest first |
| `GET /api/admin/users` | super admin | who has signed in |
| `POST /api/reports` | signed in | `{"text": "...", "game_slug": "minecraft" or null}`; rate-limited |
| `GET /api/admin/reports` | super admin | issue reports, newest first |
| `GET /api/reports/investigate?token=` | super admin | the report behind an email link, a CSRF token and the brief (no side effects) |
| `POST /api/reports/{id}/investigate` | super admin | `{"token", "csrf"}`: use the link once and start the look-only investigation |

Health rule for `/api/status`: should run → Running, or Starting / not yet scaled within the
game's typical start minutes (ARK 10, Minecraft 3) after it was scaled up; should be off → Off,
or Stopping / not yet scaled down within `GAMES_STOP_GRACE_MINUTES`. No reading from the
cluster → 503.

## Data model

`users` (email, name, Google sub, last login, session version), `games` (slug, name,
namespace, deployment, join address and steps, typical start minutes, last scale times),
`game_managers` (game, email), `desired_states`, `audit_log` (who, what, when, from, to,
detail), `issue_reports` (reporter, game, text, email status, investigate link nonce and use).

`desired_states` is a history: each change inserts a row and a game's current state is its
newest row. `mode` is a plain string (`off`, `on_until` with `until`, `always_on`) checked by
the app, and `params` is JSON for mode-specific data, so a later `schedule` mode is a new value
with its rules in `params`: no enum or constraint to migrate, and old rows read the same.

## Development

```bash
cp .env.example .env
make setup      # uv sync (backend) + pnpm install (frontend)
make dev        # Postgres in Docker, API on :8001, Vite on :5173
make test       # pytest against the throwaway Postgres on :5433, then vitest
make lint
```

Tooling (repo standard): Python 3.11 with uv (`backend/pyproject.toml`, `backend/uv.lock`,
`backend/.python-version`), Node 26 (`.nvmrc`) with pnpm (`frontend/package.json`
`packageManager`, `frontend/pnpm-lock.yaml`). Add packages with `uv add` / `pnpm add`, never
with a version from memory.

Tests: the backend suite drives the reconciler with a fake Kubernetes client (scaling, expiry,
idempotence, restarts, errors, dry run, the advisory lock), the permission rules (manager,
non-manager, super admin) and the status rule; the frontend has Vitest tests for the game card
and time formatting.

## Security scans

`.github/workflows/security.yml` runs the shared MCheli scans
([details](https://github.com/MCheli/.github#security-scans)): gitleaks, OSV-Scanner and Semgrep on
every PR, plus a weekly full scan including the published image.
