# One-command setup and the everyday checks.
# Needs uv, pnpm 12 (package.json "packageManager"), Node 26 (.nvmrc) and Docker for the local
# Postgres containers (docker-compose.yml). Python 3.11 comes from uv itself.
.PHONY: setup test test-backend test-frontend lint db db-test dev dev-backend dev-frontend

setup:
	cd backend && uv sync
	cd frontend && pnpm install

test: test-backend test-frontend

test-backend: db-test
	cd backend && uv run pytest

test-frontend:
	cd frontend && pnpm test

lint:
	cd backend && uv run ruff check . && uv run black --check .
	cd frontend && pnpm lint

db:
	docker compose up -d --wait db

db-test:
	docker compose up -d --wait db-test

# API on :8001 with reload + Vite on :5173 (proxies /api to :8001). Reads the root .env.
dev:
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend: db
	cd backend && uv run alembic upgrade head && uv run uvicorn app.main:app --reload --port 8001

dev-frontend:
	cd frontend && pnpm dev
