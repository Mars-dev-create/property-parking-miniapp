#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
FRONTEND_DIR="$ROOT/frontend"
POSTGRES_CONTAINER="${PROPERTY_H5_POSTGRES_CONTAINER:-property-parking-miniapp-postgres-1}"
KEYCHAIN_ACCOUNT="property-parking-miniapp"
DEMO_DATABASE="property_parking_h5_demo"
API_PORT="8000"
H5_PORT="4174"

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "缺少命令：$1" >&2
    exit 1
  }
}

require_free_port() {
  local port="$1"
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "端口 $port 已被占用，请先停止对应本地服务。" >&2
    exit 1
  fi
}

keychain_secret() {
  security find-generic-password \
    -a "$KEYCHAIN_ACCOUNT" \
    -s "$1" \
    -w
}

cleanup() {
  local status=$?
  trap - EXIT INT TERM
  if [[ -n "${frontend_pid:-}" ]]; then
    kill "$frontend_pid" >/dev/null 2>&1 || true
  fi
  if [[ -n "${worker_pid:-}" ]]; then
    kill "$worker_pid" >/dev/null 2>&1 || true
  fi
  if [[ -n "${export_worker_pid:-}" ]]; then
    kill "$export_worker_pid" >/dev/null 2>&1 || true
  fi
  if [[ -n "${backend_pid:-}" ]]; then
    kill "$backend_pid" >/dev/null 2>&1 || true
  fi
  wait >/dev/null 2>&1 || true
  exit "$status"
}

require_command curl
require_command docker
require_command lsof
require_command pnpm
require_command security
require_command uv
require_free_port "$API_PORT"
require_free_port "$H5_PORT"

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

postgres_user="$(
  docker inspect "$POSTGRES_CONTAINER" --format '{{range .Config.Env}}{{println .}}{{end}}' |
    awk -F= '/^POSTGRES_USER=/{print substr($0,index($0,"=")+1)}'
)"
postgres_password="$(
  docker inspect "$POSTGRES_CONTAINER" --format '{{range .Config.Env}}{{println .}}{{end}}' |
    awk -F= '/^POSTGRES_PASSWORD=/{print substr($0,index($0,"=")+1)}'
)"
if [[ -z "$postgres_user" || -z "$postgres_password" ]]; then
  echo "无法从本地容器读取 PostgreSQL 开发配置。" >&2
  exit 1
fi
if ! docker exec "$POSTGRES_CONTAINER" psql -U "$postgres_user" -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='${DEMO_DATABASE}'" | grep -q 1; then
  docker exec "$POSTGRES_CONTAINER" createdb -U "$postgres_user" -O "$postgres_user" "$DEMO_DATABASE"
fi
database_url="postgresql+asyncpg://${postgres_user}:${postgres_password}@127.0.0.1:5432/${DEMO_DATABASE}"

trap cleanup EXIT INT TERM

"$ROOT/scripts/reset-h5-demo.sh"

(
  cd "$BACKEND_DIR"
  export APP_ENV=development
  export WECHAT_AUTH_MODE=development_persona
  export RATE_LIMIT_LOGIN_MAX=100
  export DATABASE_URL="$database_url"
  export RATE_LIMIT_HASH_KEY="$(keychain_secret rate-limit-hash)"
  export IDENTITY_HASH_KEY="$(keychain_secret identity-hash)"
  export IDENTITY_ENCRYPTION_KEY="$(keychain_secret identity-encryption)"
  export SESSION_TOKEN_HASH_KEY="$(keychain_secret session-token-hash)"
  export INVITATION_CODE_KEY="$(keychain_secret invitation-code)"
  export SUBJECT_DATA_KEY="$(keychain_secret person-data)"
  export VEHICLE_DATA_KEY="$(keychain_secret vehicle-data)"
  export FILE_STORAGE_DIR="$BACKEND_DIR/.data/files"
  export EXPORT_STORAGE_DIR="$BACKEND_DIR/.data/exports"
  exec uv run uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT"
) &
backend_pid=$!

for _ in {1..40}; do
  if curl --fail --silent "http://127.0.0.1:$API_PORT/api/v1/health/ready" >/dev/null; then
    break
  fi
  if ! kill -0 "$backend_pid" >/dev/null 2>&1; then
    echo "本地 API 启动失败。" >&2
    exit 1
  fi
  sleep 0.25
done

if ! curl --fail --silent "http://127.0.0.1:$API_PORT/api/v1/health/ready" >/dev/null; then
  echo "本地 API 未在预期时间内就绪。" >&2
  exit 1
fi

(
  cd "$BACKEND_DIR"
  export APP_ENV=development
  export DATABASE_URL="$database_url"
  export RATE_LIMIT_HASH_KEY="$(keychain_secret rate-limit-hash)"
  export IDENTITY_HASH_KEY="$(keychain_secret identity-hash)"
  export IDENTITY_ENCRYPTION_KEY="$(keychain_secret identity-encryption)"
  export SESSION_TOKEN_HASH_KEY="$(keychain_secret session-token-hash)"
  export INVITATION_CODE_KEY="$(keychain_secret invitation-code)"
  export SUBJECT_DATA_KEY="$(keychain_secret person-data)"
  export VEHICLE_DATA_KEY="$(keychain_secret vehicle-data)"
  export FILE_STORAGE_DIR="$BACKEND_DIR/.data/files"
  export EXPORT_STORAGE_DIR="$BACKEND_DIR/.data/exports"
  exec uv run python -m app.worker
) &
worker_pid=$!

sleep 0.25
if ! kill -0 "$worker_pid" >/dev/null 2>&1; then
  echo "本地 Outbox worker 启动失败。" >&2
  exit 1
fi

(
  cd "$BACKEND_DIR"
  export APP_ENV=development
  export DATABASE_URL="$database_url"
  export RATE_LIMIT_HASH_KEY="$(keychain_secret rate-limit-hash)"
  export IDENTITY_HASH_KEY="$(keychain_secret identity-hash)"
  export IDENTITY_ENCRYPTION_KEY="$(keychain_secret identity-encryption)"
  export SESSION_TOKEN_HASH_KEY="$(keychain_secret session-token-hash)"
  export INVITATION_CODE_KEY="$(keychain_secret invitation-code)"
  export SUBJECT_DATA_KEY="$(keychain_secret person-data)"
  export VEHICLE_DATA_KEY="$(keychain_secret vehicle-data)"
  export FILE_STORAGE_DIR="$BACKEND_DIR/.data/files"
  export EXPORT_STORAGE_DIR="$BACKEND_DIR/.data/exports"
  exec uv run python -m app.export_worker
) &
export_worker_pid=$!

sleep 0.25
if ! kill -0 "$export_worker_pid" >/dev/null 2>&1; then
  echo "本地 Export worker 启动失败。" >&2
  exit 1
fi

(
  cd "$FRONTEND_DIR"
  export VITE_APP_ENV=development
  export VITE_API_BASE_URL="http://127.0.0.1:$API_PORT/api/v1"
  export VITE_WECHAT_LOGIN_ENABLED=false
  export VITE_H5_DEV_LOGIN_ENABLED=true
  exec pnpm dev:h5 --host 127.0.0.1 --port "$H5_PORT"
) &
frontend_pid=$!

echo "H5 真实开发环境已启动：http://127.0.0.1:$H5_PORT"
echo "使用 Ctrl+C 同时停止 H5、本地 API、Outbox 与 Export worker。"

wait "$frontend_pid"
