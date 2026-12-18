#!/usr/bin/env bash
set -euo pipefail
set +o xtrace

DEPLOY_ROOT="${PROPERTY_DEPLOY_ROOT:-/opt/property-parking}"
DEPLOY_DIR="$DEPLOY_ROOT/deploy/self-hosted"
H5_ROOT="${PROPERTY_H5_ROOT:-/var/www/property-parking-h5}"
H5_CURRENT="$H5_ROOT/current"
ENV_FILE="${PROPERTY_APP_ENV_FILE:-$DEPLOY_DIR/.env}"
STATE_FILE=""
RESTORE_DATABASE=0

usage() {
  echo "Usage: rollback.sh --state-file <previous.json>" >&2
  echo "Refuses database restore, volume delete, compose down -v, and Alembic downgrade." >&2
  exit 2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --state-file)
      [[ $# -ge 2 ]] || usage
      STATE_FILE="$2"
      shift 2
      ;;
    --restore-database)
      echo "database restore is not allowed from automatic rollback" >&2
      exit 1
      ;;
    *)
      usage
      ;;
  esac
done

if [[ -z "$STATE_FILE" || ! -f "$STATE_FILE" ]]; then
  echo "rollback state file is required" >&2
  exit 1
fi
if [[ "$RESTORE_DATABASE" -ne 0 ]]; then
  echo "database restore is not allowed from automatic rollback" >&2
  exit 1
fi

cd "$DEPLOY_DIR"

eval "$(
  python3 - "$STATE_FILE" <<'PY'
import json
import shlex
import sys
from pathlib import Path

state = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
h5_current = state.get("h5_current") or ""
images = state.get("images") or {}
print(f"PREVIOUS_H5={shlex.quote(str(h5_current))}")
print(f"PREVIOUS_API={shlex.quote(str(images.get('api') or ''))}")
print(f"PREVIOUS_OUTBOX={shlex.quote(str(images.get('outbox-worker') or ''))}")
print(f"PREVIOUS_EXPORT={shlex.quote(str(images.get('export-worker') or ''))}")
PY
)"

if [[ -n "$PREVIOUS_H5" ]]; then
  ln -sfn "$PREVIOUS_H5" "$H5_CURRENT"
else
  echo "no previous H5 pointer recorded; leaving current unchanged" >&2
fi

retag_previous_image() {
  local recorded="$1"
  local image_id image_name
  [[ -n "$recorded" ]] || return 0
  image_id="${recorded%% *}"
  image_name="${recorded#* }"
  if [[ -z "$image_id" || "$image_id" == "$recorded" || -z "$image_name" ]]; then
    echo "previous image record is incomplete" >&2
    return 1
  fi
  docker tag "$image_id" "$image_name"
}

retag_previous_image "$PREVIOUS_API"
retag_previous_image "$PREVIOUS_OUTBOX"
retag_previous_image "$PREVIOUS_EXPORT"

if [[ -n "$PREVIOUS_API$PREVIOUS_OUTBOX$PREVIOUS_EXPORT" ]]; then
  PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" \
    up -d --no-build --force-recreate api outbox-worker export-worker
fi

echo "PASS rollback restored previous H5 pointer and images without deleting volumes"
