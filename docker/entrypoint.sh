#!/bin/sh
set -e

echo "[entrypoint] waiting for database..."
i=0
until python - <<'PY' 2>/dev/null
import asyncio, asyncpg, os
url = os.environ["GAMES_DATABASE_URL"].replace("postgresql+asyncpg", "postgresql")
async def go():
    c = await asyncpg.connect(url)
    await c.close()
asyncio.run(go())
PY
do
  i=$((i+1))
  if [ "$i" -ge 60 ]; then
    echo "[entrypoint] database not reachable after 60s; failing"
    exit 1
  fi
  sleep 1
done
echo "[entrypoint] database ready"

cd /app/backend
echo "[entrypoint] running alembic upgrade head"
alembic upgrade head

echo "[entrypoint] starting app: $*"
exec "$@"
