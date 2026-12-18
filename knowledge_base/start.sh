#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source knowledge_base/runtime.sh

DATABASE="knowledge_base/artifacts/knowledge.db"
PYTHON_BIN="$(resolve_kb_python)" || {
  echo "FAIL Python 3 is required for knowledge-base server"
  exit 1
}
START_REPORT="${TMPDIR:-/tmp}/property-kb-start-$$.md"
trap 'rm -f "$START_REPORT"' EXIT

"$PYTHON_BIN" -m knowledge_base.cli sync --report "$START_REPORT" >/dev/null
rm -f "$START_REPORT"
trap - EXIT

"$PYTHON_BIN" -m knowledge_base.cli check >/dev/null
exec "$PYTHON_BIN" -m knowledge_base.cli serve --bind "${KB_BIND:-127.0.0.1}" --port "${KB_PORT:-4190}"
