#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
POSTGRES_CONTAINER="${PROPERTY_H5_POSTGRES_CONTAINER:-property-parking-miniapp-postgres-1}"
PERFORMANCE_DATABASE="property_parking_h5_performance"
OUTPUT="$ROOT/.planning/h5-all-functions-execution-20260813/statistics-performance.md"

for command_name in docker uv; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "缺少命令：$command_name" >&2
    exit 1
  }
done

if [[ "$PERFORMANCE_DATABASE" != "property_parking_h5_performance" ]]; then
  echo "拒绝操作非固定统计性能数据库。" >&2
  exit 1
fi
if ! docker inspect "$POSTGRES_CONTAINER" >/dev/null 2>&1; then
  echo "未找到本地 PostgreSQL 容器：$POSTGRES_CONTAINER" >&2
  exit 1
fi
if [[ "$(docker inspect -f '{{.State.Running}}' "$POSTGRES_CONTAINER")" != "true" ]]; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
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
  -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${PERFORMANCE_DATABASE}' AND pid <> pg_backend_pid();" \
  >/dev/null
docker exec "$POSTGRES_CONTAINER" dropdb -U "$postgres_user" --if-exists "$PERFORMANCE_DATABASE"
docker exec "$POSTGRES_CONTAINER" createdb -U "$postgres_user" -O "$postgres_user" "$PERFORMANCE_DATABASE"

database_url="postgresql+asyncpg://${postgres_user}:${postgres_password}@127.0.0.1:5432/${PERFORMANCE_DATABASE}"
(
  cd "$BACKEND_DIR"
  export APP_ENV=test
  export DATABASE_URL="$database_url"
  uv run alembic upgrade head
  uv run python -m app.dev.seed_statistics_performance --database-url "$database_url"
  uv run python -m app.dev.benchmark_statistics \
    --database-url "$database_url" \
    --output "$OUTPUT"
)

echo "统计目标规模数据库、基准与脱敏计划已生成。"
echo "结果：$OUTPUT"
