#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${PROPERTY_APP_ENV_FILE:-$SCRIPT_DIR/.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "release environment file not found" >&2
  exit 1
fi

if file_mode="$(stat -L -f '%Lp' "$ENV_FILE" 2>/dev/null)"; then
  :
else
  file_mode="$(stat -Lc '%a' "$ENV_FILE")"
fi
if [[ "$file_mode" != "600" ]]; then
  echo "release environment file permissions must be 600" >&2
  exit 1
fi

cd "$SCRIPT_DIR"
PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" config --quiet
PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" run --rm --no-deps api \
  /app/.venv/bin/python -m app.release_preflight

echo "PASS release configuration preflight"
