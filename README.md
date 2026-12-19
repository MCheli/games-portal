# Games portal

**[games.markcheli.com](https://games.markcheli.com)**: a small self-hosted web app that lets my
friends turn the game servers in my homelab on and off themselves. They sign in with Google,
press a button, and the server is up a few minutes later.

![The sign-in page](docs/signin.png)

## Why

The game servers (ARK: Survival Ascended, Minecraft, more later) run on a Dell R630 in my
basement. ARK alone holds around 12 GB of RAM and a CPU core while nobody is playing. Before
this app, a friend had to message me and wait for me to start a server. Now they start it
themselves for as long as they need, and it turns itself off afterwards.

## What it does

- **Google sign-in, per-game access.** Anyone with a verified Google account can sign in, but
  they only see the games whose manager list includes their email. Super admins manage every
  game, edit the manager lists, and read the audit log. Everyone else is asked to request
  access.
- **Invite email.** An address newly added to a game's manager list (on save or when a game is
  added) gets one short email saying it can now turn that game on and off, signed in with that
  Google address. Re-saving the same list sends nothing. A failed send never blocks the save:
  it is logged, audited (`invite_failed`) and shown on the admin page. Each current manager has
  a "Resend invite" button (super admin only, audited). On Cloudflare's Workers Free plan only
  verified destination addresses receive it; others fail with Cloudflare code 10208.
- **Timers and always-on.** Turn a game on for 6 hours, 1 day, 3 days or a custom number of
  hours; extend a running window; keep it always on; turn it off after a set time; or turn it
  off now.
- **A reconciler, not a script.** A loop in the app runs every 60 s, and right away after any
  button press. It ends expired windows and scales each game's Deployment to match. Desired
  state lives in Postgres as a history, so the loop is idempotent and survives restarts: a
  timer that runs out while the portal is down is enforced on the first pass. A Postgres
  advisory lock keeps the passes from overlapping, and every scale, button press and admin
  edit is written to the audit log.
- **Status you can read.** Each game card shows a live phase in plain words: starting,
  downloading updates, loading the world, ready to join, saving and stopping, stopped,
  crashed. It is worked out from the Deployment, the pod's status and markers in the real
  server logs. A "Show server log" terminal tails the last 100 lines.
- **How to join.** Managers see a panel on each game with the join address, a copy button and
  numbered steps, all editable on the admin page. The public status endpoint never includes
  them.
- **Report an issue.** Any signed-in user can send a short, rate-limited report. It is stored,
  listed on the admin page and emailed to the admin, with an "Investigate with an agent" link
  (see below).
- **Monitoring.** `/api/status/<slug>` answers 200 when a game is where it should be, or on its
  way there, and 503 otherwise, for Uptime Kuma.
- **Look.** A retro arcade theme in pure CSS: neon cabinets coloured by status, pulsing LEDs, a
  CRT "power on" when a game starts, and an attract-mode sign-in page. Every animation stops
  under `prefers-reduced-motion`. The fonts (Press Start 2P, VT323) are self-hosted under the
  SIL Open Font License. There is no game art, and game names are plain text.

## Architecture

```
 Browser ──HTTPS──▶ nginx edge ──▶ games-portal (one container)
                                   ├─ Vue 3 SPA (Vite, Pinia, Tailwind 4)
                                   ├─ FastAPI /api (Authlib Google OAuth, JWT cookie)
                                   ├─ reconciler loop ──▶ Kubernetes API: deployments/scale 0↔1
                                   └─ SQLAlchemy + Alembic ──▶ Postgres (state, audit, reports)
```

- **Backend:** Python 3.11, FastAPI, Authlib (Google OpenID Connect, scopes `openid email
  profile` only), JWT session cookies (`__Host-` cookie in production, revocable through a
  per-user session version), SQLAlchemy 2 async with asyncpg, Alembic, uv.
- **Frontend:** Vue 3, Vite, Pinia, Tailwind CSS 4, pnpm, Vitest.
- **Runtime:** one image (`ghcr.io/mcheli/games-portal`) serves `/api` and the built frontend.
  It runs migrations, then uvicorn as a non-root user.
- **Platform:** k3s on the R630, deployed GitOps-style with Argo CD. CI builds and pushes
  `:latest` and `:<sha>` from `main`, and Argo CD Image Updater rolls it out. Secrets
  (Google client, email token, JWT key, admin list) come from an External Secrets-managed Secret,
  never from this repo.
- **Least-privilege scaling.** The portal's ServiceAccount has a Role in each game's
  namespace. The Role is pinned by `resourceNames` to that game's Deployment and allows only
  `get` and `scale`, plus `list pods` and `get pods/log` for the log panel. It never execs,
  attaches or reads Secrets. On top of RBAC, a **ValidatingAdmissionPolicy** (CEL) rejects any
  request from the portal's ServiceAccount that isn't a `scale` with replicas 0 or 1. Even a
  compromised portal can't change a game's image, command or size. The client refuses any
  other value too, and each game's Argo CD app ignores `spec.replicas`.
- **Log filtering.** Server logs are filtered on the server before they reach the browser
  (`backend/app/services/gamelog.py`). Lines that mention passwords, tokens, secrets, RCON,
  admin or console commands, or the server's start parameters are dropped. IP addresses
  (validated with `ipaddress`), emails, player UUIDs and token-like strings are redacted.
  ANSI codes are stripped and download progress bars collapse to one line. The browser
  renders the lines as plain text. The endpoint is rate-limited and cached per game.
- **Report flow with signed one-time links.** The emailed "Investigate with an agent" link
  carries an `itsdangerous` token. The token is signed with the app secret and a purpose
  salt, names one report and its random nonce, and expires after 72 h. The page it opens
  needs a super admin's own session and only reads. Starting an investigation is a POST with
  a CSRF token bound to that admin, report and nonce, plus an Origin check and an atomic
  single use (`UPDATE … WHERE investigated_at IS NULL`). Someone who gets hold of the link
  can do nothing with it. The investigation brief fences the friend's text as untrusted data,
  so it can't close the fence and issue instructions.
- **Privacy.** `/privacy` is public and says exactly what the tables and logs keep.

Tests: pytest against a throwaway Postgres covers the reconciler (scaling, expiry,
idempotence, restarts, errors, dry run, the lock), the permission rules, the status rule,
the log filter (real and hostile lines) and the report flow. Vitest covers the UI. CI also
smoke-tests the built image. Gitleaks, OSV-Scanner and Semgrep run on every PR.

## Image

`ghcr.io/mcheli/games-portal` (the image is private). CI pushes `:latest` and `:<short sha>`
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
| `GAMES_PUBLIC_URL` | `http://localhost:5173` | the site's address, for the links in report and invite emails |
| `GAMES_REPORT_EMAIL_TO` | empty | where issue reports are emailed; empty: not emailed |
| `GAMES_CF_EMAIL_TOKEN` | empty | Cloudflare account API token (Email Sending: Edit); set, reports go through Cloudflare's Email Service REST API instead of SMTP; from the Secret |
| `GAMES_CF_ACCOUNT_ID` | Mark's account | Cloudflare account that sends |
| `GAMES_CF_EMAIL_FROM`, `_FROM_NAME` | `games@markcheli.com`, `Games portal` | sender (its domain needs Cloudflare Email Routing or Email Sending) |
| `GAMES_SMTP_HOST`, `_PORT` | empty, `465` | SMTP server (465 implicit TLS, else STARTTLS), e.g. `smtp.gmail.com` |
| `GAMES_SMTP_USERNAME`, `_PASSWORD` | empty | SMTP login, the fallback when no Cloudflare token (Gmail: the address and an app password); from the Secret |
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
| `PUT /api/admin/games/{slug}/managers` | super admin | `{"emails": [...]}`; emails new addresses their invite, returns `invites` (email, status, detail) |
| `POST /api/admin/games/{slug}/managers/invite` | super admin | `{"email": "..."}`: resend one current manager their invite |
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
