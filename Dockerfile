# syntax=docker/dockerfile:1.7
# Versions and digests looked up at the source on 2026-12-16: pnpm 12.29.0 (npm registry),
# python 3.11.18 (same as the tasks app), uv 0.13.17 (PyPI). Digests from Docker Hub / ghcr.io
# manifests. 2026-12-19: node 26.15.1 (the Dec 17 security release) and the python
# 3.11.18-slim digest rebuilt that day.

# ---- Stage 1: build the Vue frontend ----
FROM node:26.15.1-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS frontend-build
WORKDIR /app/frontend
# pnpm only in this stage (package.json's packageManager version); the runtime has no Node.
RUN npm install -g pnpm@12.29.0 --no-audit --no-fund
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---- Stage 2: Python dependencies (build toolchain lives here only) ----
FROM python:3.11.18-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf AS python-deps
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
# uv.lock pins every library; uv is bind-mounted for this one step so it never lands in a layer.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON=/usr/local/bin/python3.11 \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /build
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.17@sha256:8378047194bd6f361220fb1a9af9cebb3f348ae967f2c7d5997d47fc3dd64fe9,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---- Stage 3: runtime (no compiler, no curl, no Node) ----
# Same tag and digest as python-deps; bump them together.
FROM python:3.11.18-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
# Debian security fixes newer than the base tag; the system pip/setuptools/wheel are removed
# (the app runs from /opt/venv and never uses them).
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip setuptools wheel

COPY --from=python-deps /opt/venv /opt/venv
RUN useradd --uid 1000 --create-home --shell /bin/bash app
WORKDIR /app
COPY backend/ ./backend/
COPY --from=frontend-build /app/frontend/dist ./static/
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && chown -R app:app /app

USER app
WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=20s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).read()"]

ENTRYPOINT ["/entrypoint.sh"]
# One worker: the reconciler loop runs in the app process (an advisory lock keeps passes
# single anyway), and the portal's traffic is a handful of friends.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*"]
