#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
source knowledge_base/runtime.sh

MODE="${1:---full}"
if [[ "$MODE" != "--quick" && "$MODE" != "--full" ]]; then
  echo "Usage: ./knowledge_base/verify.sh [--quick|--full]"
  exit 2
fi

if ! command -v rg >/dev/null 2>&1; then
  if command -v rg.exe >/dev/null 2>&1; then
    rg() {
      rg.exe "$@"
    }
  else
    echo "FAIL ripgrep is required"
    exit 1
  fi
fi

NODE_CHECK_AVAILABLE=true
if ! command -v node >/dev/null 2>&1; then
  NODE_CHECK_AVAILABLE=false
fi

PYTHON_BIN="$(resolve_kb_python)" || {
  echo "FAIL Python 3 is required for knowledge-base verification"
  exit 1
}

"$PYTHON_BIN" -m py_compile \
  knowledge_base/__init__.py \
  knowledge_base/store.py \
  knowledge_base/cli.py \
  knowledge_base/server.py \
  knowledge_base/tests/test_store.py
"$PYTHON_BIN" -m json.tool knowledge_base/catalog/features.json >/dev/null
if [[ "$NODE_CHECK_AVAILABLE" == true ]]; then
  node --check knowledge_base/web/app.js
else
  echo "SKIP Node.js syntax check: Node.js is unavailable in the current shell"
fi
"$PYTHON_BIN" -m unittest knowledge_base.tests.test_store
"$PYTHON_BIN" -m knowledge_base.cli freshness --staged >/dev/null

if [[ "$MODE" == "--quick" ]]; then
  echo "PASS quick knowledge-base verification"
  exit 0
fi

VERIFY_REPORT="${TMPDIR:-/tmp}/property-kb-verify-$$.md"
"$PYTHON_BIN" -m knowledge_base.cli sync --report "$VERIFY_REPORT" >/dev/null
rm -f "$VERIFY_REPORT"
"$PYTHON_BIN" -m knowledge_base.cli check >/dev/null

KB_PORT=4191 "$PYTHON_BIN" -m knowledge_base.cli serve --bind 127.0.0.1 --port 4191 >/tmp/property-kb-server.log 2>&1 &
SERVER_PID=$!
trap 'kill "$SERVER_PID" 2>/dev/null || true' EXIT

for _ in {1..40}; do
  if curl --fail --silent http://127.0.0.1:4191/api/health >/dev/null; then
    break
  fi
  sleep 0.1
done

curl --fail --silent http://127.0.0.1:4191/ | rg -q "项目知识库"
curl --fail --silent http://127.0.0.1:4191/api/status | rg -q '"features"'
curl --fail --silent 'http://127.0.0.1:4191/api/feature?id=AUTH-SCOPE-LIFECYCLE' | rg -q '7262db6341d18de686661b2a093c28f45189e100'
curl --fail --silent 'http://127.0.0.1:4191/api/features?status=partial' | rg -q 'REAL-WECHAT-REVIEW'
curl --fail --silent 'http://127.0.0.1:4191/api/search?q=%E5%BE%AE%E4%BF%A1%E7%99%BB%E5%BD%95' | rg -q '微信'

echo "PASS full knowledge-base verification"
