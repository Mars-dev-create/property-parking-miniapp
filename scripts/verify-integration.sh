#!/usr/bin/env bash
# Run backend tests against throwaway PostgreSQL databases. This is the
# release-gate companion to verify.sh --full, which skips DB-backed tests when
# TEST_DATABASE_URL is not configured.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

command -v uv >/dev/null 2>&1 || {
  echo "FAIL uv is required for integration verification" >&2
  exit 1
}

exec uv run python "$ROOT/scripts/run_integration_tests.py" "$@"
