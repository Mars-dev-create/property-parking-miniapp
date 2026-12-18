#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source knowledge_base/runtime.sh

PYTHON_BIN="$(resolve_kb_python)" || {
  echo "FAIL Python 3 is required for knowledge-base update"
  exit 1
}

DATABASE="knowledge_base/artifacts/knowledge.db"
BACKUP_DIR="knowledge_base/backups"

if [[ -f "$DATABASE" ]]; then
  mkdir -p "$BACKUP_DIR"
  cp "$DATABASE" "$BACKUP_DIR/knowledge-$(date +%Y%m%d-%H%M%S).db"
  find "$BACKUP_DIR" -type f -name 'knowledge-*.db' -print0 \
    | xargs -0 ls -1t 2>/dev/null \
    | tail -n +11 \
    | xargs rm -f
fi

"$PYTHON_BIN" -m knowledge_base.cli sync --staged
"$PYTHON_BIN" -m knowledge_base.cli check
"$PYTHON_BIN" -m knowledge_base.cli freshness --staged

echo "知识库已更新。启动：./knowledge_base/start.sh"
