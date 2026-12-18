#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
POSTGRES_CONTAINER="${PROPERTY_H5_POSTGRES_CONTAINER:-property-parking-miniapp-postgres-1}"
DEMO_DATABASE="property_parking_h5_demo"
KEYCHAIN_ACCOUNT="property-parking-miniapp"
MANIFEST_PATH="$BACKEND_DIR/.data/h5-demo-manifest.json"
FIXTURE_DIR="$BACKEND_DIR/.data/h5-e2e-fixtures"
EXPORT_STORAGE_DIR="$BACKEND_DIR/.data/exports"

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "缺少命令：$1" >&2
    exit 1
  }
}

keychain_secret() {
  security find-generic-password -a "$KEYCHAIN_ACCOUNT" -s "$1" -w
}

require_command docker
require_command security
require_command uv

if [[ "$DEMO_DATABASE" != "property_parking_h5_demo" ]]; then
  echo "拒绝重置非固定 H5 演示数据库。" >&2
  exit 1
fi
if ! docker inspect "$POSTGRES_CONTAINER" >/dev/null 2>&1; then
  echo "未找到本地 PostgreSQL 容器：$POSTGRES_CONTAINER" >&2
  exit 1
fi
if [[ "$(docker inspect -f '{{.State.Running}}' "$POSTGRES_CONTAINER")" != "true" ]]; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
fi

postgres_ready=false
for _ in {1..40}; do
  if docker exec "$POSTGRES_CONTAINER" pg_isready -q; then
    postgres_ready=true
    break
  fi
  sleep 0.25
done
if [[ "$postgres_ready" != "true" ]]; then
  echo "本地 PostgreSQL 容器未在预期时间内就绪：$POSTGRES_CONTAINER" >&2
  exit 1
fi

postgres_user="$({
  docker inspect "$POSTGRES_CONTAINER" --format '{{range .Config.Env}}{{println .}}{{end}}'
} | awk -F= '/^POSTGRES_USER=/{print substr($0,index($0,"=")+1)}')"
postgres_password="$({
  docker inspect "$POSTGRES_CONTAINER" --format '{{range .Config.Env}}{{println .}}{{end}}'
} | awk -F= '/^POSTGRES_PASSWORD=/{print substr($0,index($0,"=")+1)}')"

if [[ -z "$postgres_user" || -z "$postgres_password" ]]; then
  echo "无法从本地容器读取 PostgreSQL 开发配置。" >&2
  exit 1
fi

docker exec "$POSTGRES_CONTAINER" psql -U "$postgres_user" -d postgres -v ON_ERROR_STOP=1 \
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DEMO_DATABASE}' AND pid <> pg_backend_pid();" \
  >/dev/null
docker exec "$POSTGRES_CONTAINER" dropdb -U "$postgres_user" --if-exists "$DEMO_DATABASE"
docker exec "$POSTGRES_CONTAINER" createdb -U "$postgres_user" -O "$postgres_user" "$DEMO_DATABASE"

export APP_ENV=development
export WECHAT_AUTH_MODE=development_persona
export DATABASE_URL="postgresql+asyncpg://${postgres_user}:${postgres_password}@127.0.0.1:5432/${DEMO_DATABASE}"
export RATE_LIMIT_HASH_KEY="$(keychain_secret rate-limit-hash)"
export IDENTITY_HASH_KEY="$(keychain_secret identity-hash)"
export IDENTITY_ENCRYPTION_KEY="$(keychain_secret identity-encryption)"
export SESSION_TOKEN_HASH_KEY="$(keychain_secret session-token-hash)"
export INVITATION_CODE_KEY="$(keychain_secret invitation-code)"
export SUBJECT_DATA_KEY="$(keychain_secret person-data)"
export VEHICLE_DATA_KEY="$(keychain_secret vehicle-data)"
export FILE_STORAGE_DIR="$BACKEND_DIR/.data/files"
export EXPORT_STORAGE_DIR="$EXPORT_STORAGE_DIR"

mkdir -p "$EXPORT_STORAGE_DIR"
find "$EXPORT_STORAGE_DIR" -mindepth 1 -maxdepth 5 -type f -delete
find "$EXPORT_STORAGE_DIR" -mindepth 1 -maxdepth 5 -type d -empty -delete

cd "$BACKEND_DIR"
uv run alembic upgrade head
uv run python -m app.dev.seed_h5_demo --manifest "$MANIFEST_PATH"
uv run python -m app.dev.build_h5_e2e_fixtures --output-dir "$FIXTURE_DIR"

echo "H5 演示数据库已安全重置并写入确定性数据。"
echo "Manifest：$MANIFEST_PATH"
echo "E2E 文件：$FIXTURE_DIR"
