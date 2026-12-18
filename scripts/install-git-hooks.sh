#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

git config core.hooksPath .githooks
echo "PASS Git hooks installed from .githooks"
echo "pre-commit -> ./scripts/verify.sh --quick"
echo "pre-push   -> ./scripts/verify.sh --full"
