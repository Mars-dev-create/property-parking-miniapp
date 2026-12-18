#!/usr/bin/env sh
set -eu

port="${PORT:-8000}"

if [ "${RUN_DATABASE_MIGRATIONS:-false}" = "true" ]; then
  uv run --no-sync alembic upgrade head
fi

exec uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port "$port"
