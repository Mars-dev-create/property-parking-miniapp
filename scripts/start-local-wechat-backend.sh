#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
POSTGRES_CONTAINER="property-parking-miniapp-postgres-1"
KEYCHAIN_ACCOUNT="property-parking-miniapp"

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "缺少命令：$1" >&2
    exit 1
  }
}

keychain_secret() {
  security find-generic-password \
    -a "$KEYCHAIN_ACCOUNT" \
    -s "$1" \
    -w
}

require_command docker
require_command security
require_command uv

if ! docker inspect "$POSTGRES_CONTAINER" >/dev/null 2>&1; then
  echo "未找到本地 PostgreSQL 容器：$POSTGRES_CONTAINER" >&2
  exit 1
fi

if [[ "$(docker inspect -f '{{.State.Running}}' "$POSTGRES_CONTAINER")" != "true" ]]; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
fi

database_url="$(
  docker inspect "$POSTGRES_CONTAINER" --format '{{range .Config.Env}}{{println .}}{{end}}' |
    awk -F= '
      /^POSTGRES_PASSWORD=/ { password=$2 }
      /^POSTGRES_USER=/ { user=$2 }
      /^POSTGRES_DB=/ { database=$2 }
      END {
        if (!user || !password || !database) exit 1
        printf "postgresql+asyncpg://%s:%s@127.0.0.1:5432/%s", user, password, database
      }
    '
)"

export APP_ENV=development
export DATABASE_URL="$database_url"
export WECHAT_APP_ID="wxeba2686d00f4e0ad"
export WECHAT_APP_SECRET="$(keychain_secret wechat-app-secret)"
export RATE_LIMIT_HASH_KEY="$(keychain_secret rate-limit-hash)"
export IDENTITY_HASH_KEY="$(keychain_secret identity-hash)"
export IDENTITY_ENCRYPTION_KEY="$(keychain_secret identity-encryption)"
export SESSION_TOKEN_HASH_KEY="$(keychain_secret session-token-hash)"
export INVITATION_CODE_KEY="$(keychain_secret invitation-code)"
export SUBJECT_DATA_KEY="$(keychain_secret person-data)"
export VEHICLE_DATA_KEY="$(keychain_secret vehicle-data)"

cd "$BACKEND_DIR"
uv run alembic upgrade head
exec uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
