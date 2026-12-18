#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_URL="http://127.0.0.1:8000/api/v1/health/ready"
H5_URL="http://127.0.0.1:4174"

curl --fail --silent "$API_URL" >/dev/null || {
  echo "本地 API 未就绪，请先运行 ./scripts/start-h5-local.sh" >&2
  exit 1
}
curl --fail --silent "$H5_URL" >/dev/null || {
  echo "本地 H5 未就绪，请先运行 ./scripts/start-h5-local.sh" >&2
  exit 1
}

"$ROOT/scripts/check-real-e2e-boundary.sh"
cd "$ROOT/frontend"
pnpm e2e:real
