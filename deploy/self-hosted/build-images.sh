#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${PROPERTY_APP_ENV_FILE:-$SCRIPT_DIR/.env}"
attempt_timeout_seconds="${BUILD_ATTEMPT_TIMEOUT_SECONDS:-300}"
indexes=(
  "https://pypi.tuna.tsinghua.edu.cn/simple"
  "https://mirrors.aliyun.com/pypi/simple"
  "https://pypi.org/simple"
)

cd "$SCRIPT_DIR"
compose_cmd=(docker compose)
if [[ -f "$ENV_FILE" ]]; then
  compose_cmd+=(--env-file "$ENV_FILE")
fi

run_build() {
  index_url="$1"
  if command -v timeout >/dev/null 2>&1; then
    timeout --signal=INT --kill-after=15s "$attempt_timeout_seconds" \
      "${compose_cmd[@]}" build \
        --build-arg "UV_DEFAULT_INDEX=$index_url" \
        api outbox-worker export-worker
  else
    "${compose_cmd[@]}" build \
      --build-arg "UV_DEFAULT_INDEX=$index_url" \
      api outbox-worker export-worker
  fi
}

for index_url in "${indexes[@]}"; do
  printf 'BUILD_INDEX=%s\n' "$index_url"
  if run_build "$index_url"; then
    printf 'BUILD_INDEX_SUCCEEDED=%s\n' "$index_url"
    exit 0
  fi
  printf 'BUILD_INDEX_FAILED=%s\n' "$index_url" >&2
done

echo 'all configured Python package indexes failed' >&2
exit 1
