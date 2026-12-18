#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REAL_E2E_DIR="$ROOT/frontend/e2e-real"

if [[ ! -d "$REAL_E2E_DIR" ]]; then
  echo "FAIL missing real E2E directory: $REAL_E2E_DIR" >&2
  exit 1
fi

if rg -n \
  'route\s*\.\s*fulfill|route\([^)]*\)[^{]*\{[^}]*fulfill|addInitScript|localStorage\s*\.|sessionStorage\s*\.|access[_-]?token\s*[:=]\s*["'"'"']|refresh[_-]?token\s*[:=]\s*["'"'"']' \
  "$REAL_E2E_DIR"; then
  echo "FAIL real E2E may not fulfill business requests, inject storage, or hard-code tokens" >&2
  exit 1
fi

echo "PASS real E2E boundary"
