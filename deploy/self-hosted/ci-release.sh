#!/usr/bin/env bash
set -euo pipefail
set +o xtrace

DEPLOY_ROOT="${PROPERTY_DEPLOY_ROOT:-/opt/property-parking}"
DEPLOY_DIR="$DEPLOY_ROOT/deploy/self-hosted"
H5_ROOT="${PROPERTY_H5_ROOT:-/var/www/property-parking-h5}"
H5_CURRENT="$H5_ROOT/current"
RELEASES_DIR="$DEPLOY_ROOT/releases"
ENV_FILE="${PROPERTY_APP_ENV_FILE:-$DEPLOY_DIR/.env}"
LOCK_FILE="$RELEASES_DIR/ci-release.lock"
H5_ORIGIN="${PROPERTY_H5_ORIGIN:-}"
API_BASE_URL="${PROPERTY_API_BASE_URL:-}"
COMPOSE_FILE="$DEPLOY_DIR/compose.yaml"

usage() {
  echo "Usage: ci-release.sh [--commit <sha>]" >&2
  exit 2
}

RELEASE_COMMIT="${RELEASE_COMMIT:-${GITEE_COMMIT:-${GITEE_COMMIT_ID:-${COMMIT_ID:-}}}}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --commit)
      [[ $# -ge 2 ]] || usage
      RELEASE_COMMIT="$2"
      shift 2
      ;;
    *)
      usage
      ;;
  esac
done

umask 077
mkdir -p "$RELEASES_DIR" "$H5_ROOT/releases"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "another release is in progress" >&2
  exit 1
fi

cd "$DEPLOY_ROOT"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "release environment file not found" >&2
  exit 1
fi

read_env_value() {
  local key="$1"
  sed -n "s/^${key}=//p" "$ENV_FILE" |
    tail -n 1 |
    tr -d '\r' |
    sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

if [[ -z "$H5_ORIGIN" ]]; then
  H5_ORIGIN="$(read_env_value PROPERTY_H5_ORIGIN)"
fi
H5_ORIGIN="${H5_ORIGIN:-https://h5.joesix.cloud}"

if [[ -z "$API_BASE_URL" ]]; then
  API_BASE_URL="$(read_env_value PROPERTY_API_BASE_URL)"
fi
API_BASE_URL="${API_BASE_URL:-https://api.joesix.cloud/api/v1}"

if [[ -z "$RELEASE_COMMIT" ]]; then
  echo "release commit is required" >&2
  exit 1
fi
if [[ ! "$RELEASE_COMMIT" =~ ^[0-9a-f]{7,40}$ ]]; then
  echo "release commit is not a git SHA" >&2
  exit 1
fi

previous_commit="$(git rev-parse HEAD)"
git fetch origin
git checkout --force "$RELEASE_COMMIT"
git reset --hard "$RELEASE_COMMIT"
requested_commit="$(git rev-parse --verify "${RELEASE_COMMIT}^{commit}")"
if [[ "$(git rev-parse HEAD)" != "$requested_commit" ]]; then
  echo "checked-out commit does not match the requested release commit" >&2
  exit 1
fi

release_id="$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short=12 HEAD)"
# 让健康检查里的 version 跟随本次发布，而不是停留在首次部署的值。
if grep -q '^APP_VERSION=' "$ENV_FILE"; then
  sed -i "s/^APP_VERSION=.*/APP_VERSION=$release_id/" "$ENV_FILE"
else
  printf '\nAPP_VERSION=%s\n' "$release_id" >> "$ENV_FILE"
fi
release_record="$RELEASES_DIR/$release_id"
mkdir -p "$release_record"
chmod 700 "$release_record"

previous_h5=""
if [[ -L "$H5_CURRENT" ]]; then
  previous_h5="$(readlink "$H5_CURRENT")"
elif [[ -e "$H5_CURRENT" ]]; then
  echo "H5 current pointer must be a symlink" >&2
  exit 1
fi

service_image_id() {
  local service="$1"
  local container_id
  container_id="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps -q "$service" || true)"
  if [[ -z "$container_id" ]]; then
    echo ""
    return 0
  fi
  docker inspect --format '{{.Image}} {{.Config.Image}}' "$container_id" 2>/dev/null || true
}

previous_api="$(service_image_id api)"
previous_outbox="$(service_image_id outbox-worker)"
previous_export="$(service_image_id export-worker)"
schema_changed=0
h5_switched=0
new_h5_dir="$H5_ROOT/releases/$release_id"

PREVIOUS_JSON_PATH="$release_record/previous.json" \
PREVIOUS_RELEASE_ID="$release_id" \
PREVIOUS_COMMIT="$previous_commit" \
PREVIOUS_H5="$previous_h5" \
PREVIOUS_API="$previous_api" \
PREVIOUS_OUTBOX="$previous_outbox" \
PREVIOUS_EXPORT="$previous_export" \
python3 - <<'PY'
import json
import os
from pathlib import Path

path = Path(os.environ["PREVIOUS_JSON_PATH"])
path.write_text(
    json.dumps(
        {
            "release_id": os.environ["PREVIOUS_RELEASE_ID"],
            "commit": os.environ["PREVIOUS_COMMIT"],
            "h5_current": os.environ.get("PREVIOUS_H5", ""),
            "images": {
                "api": os.environ.get("PREVIOUS_API", ""),
                "outbox-worker": os.environ.get("PREVIOUS_OUTBOX", ""),
                "export-worker": os.environ.get("PREVIOUS_EXPORT", ""),
            },
        },
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    )
    + "\n",
    encoding="utf-8",
)
os.chmod(path, 0o600)
PY

extract_operator_token() {
  PROPERTY_APP_ENV_FILE="$ENV_FILE" python3 - <<'PY'
from pathlib import Path
import os

path = Path(os.environ["PROPERTY_APP_ENV_FILE"])
for raw_line in path.read_text(encoding="utf-8").splitlines():
    line = raw_line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    if name == "OPERATOR_HEALTH_TOKEN":
        print(value.strip().strip("'").strip('"'), end="")
        raise SystemExit(0)
raise SystemExit("operator token missing from release environment file")
PY
}

run_smoke() {
  local token
  token="$(extract_operator_token)"
  OPERATOR_HEALTH_TOKEN="$token" python3 "$DEPLOY_DIR/postdeploy_smoke.py" \
    --h5-origin "$H5_ORIGIN" \
    --api-base-url "$API_BASE_URL"
}

switch_h5_current() {
  local target="$1"
  if [[ -z "$target" ]]; then
    echo "H5 rollback target is empty; leaving current pointer unchanged" >&2
    return 1
  fi
  ln -sfn "$target" "$H5_CURRENT"
}

retag_previous_image() {
  local recorded="$1"
  local image_id image_name
  image_id="${recorded%% *}"
  image_name="${recorded#* }"
  if [[ -z "$image_id" || "$image_id" == "$recorded" ]]; then
    return 1
  fi
  docker tag "$image_id" "$image_name"
}

restore_previous_images() {
  local restored=0
  if [[ -n "$previous_api" ]] && retag_previous_image "$previous_api"; then
    restored=1
  fi
  if [[ -n "$previous_outbox" ]] && retag_previous_image "$previous_outbox"; then
    restored=1
  fi
  if [[ -n "$previous_export" ]] && retag_previous_image "$previous_export"; then
    restored=1
  fi
  if [[ "$restored" -eq 1 ]]; then
    (
      cd "$DEPLOY_DIR"
      PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" \
        up -d --no-build --force-recreate api outbox-worker export-worker
    )
  fi
}

rollback_if_safe() {
  if [[ "$h5_switched" -eq 1 && -n "$previous_h5" ]]; then
    switch_h5_current "$previous_h5" || true
    h5_switched=0
  fi
  if [[ "$schema_changed" -eq 0 ]]; then
    restore_previous_images || true
  else
    echo "schema already changed; skipping automatic image rollback" >&2
  fi
}

on_failure() {
  rollback_if_safe
}
trap on_failure ERR

"$DEPLOY_DIR/backup.sh"
latest_backup="$(ls -1t "$DEPLOY_ROOT/backups"/property_parking_*.sql.gz | head -1)"
test -s "$latest_backup"
cp -p "$latest_backup" "$release_record/property_parking.sql.gz"
sha256sum "$release_record/property_parking.sql.gz" >"$release_record/property_parking.sql.gz.sha256"

backup_named_volume() {
  local volume_name="$1"
  local output_name="$2"
  if ! docker volume inspect "$volume_name" >/dev/null 2>&1; then
    return 0
  fi
  docker run --rm \
    -v "$volume_name":/volume:ro \
    -v "$release_record":/backup \
    alpine:3.20 \
    tar -czf "/backup/$output_name" -C /volume .
}

if api_container="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps -q api 2>/dev/null || true)" &&
  [[ -n "$api_container" ]]; then
  while read -r volume_name destination; do
    case "$destination" in
      /app/.data/files)
        backup_named_volume "$volume_name" "governed_files.tar.gz"
        ;;
      /app/.data/import-workbooks)
        backup_named_volume "$volume_name" "import_workbooks.tar.gz"
        ;;
      /app/.data/exports)
        backup_named_volume "$volume_name" "export_files.tar.gz"
        ;;
    esac
  done < <(
    docker inspect --format '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{.Destination}}{{"\n"}}{{end}}{{end}}' \
      "$api_container"
  )
fi
if export_container="$(docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" ps -q export-worker 2>/dev/null || true)" &&
  [[ -n "$export_container" ]]; then
  while read -r volume_name destination; do
    if [[ "$destination" == "/app/.data/exports" ]]; then
      backup_named_volume "$volume_name" "export_files.tar.gz"
    fi
  done < <(
    docker inspect --format '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{.Destination}}{{"\n"}}{{end}}{{end}}' \
      "$export_container"
  )
fi

(
  cd "$DEPLOY_ROOT/frontend"
  if command -v corepack >/dev/null 2>&1; then
    corepack enable
    corepack prepare pnpm@11.5.1 --activate
  fi
  pnpm install --frozen-lockfile
  VITE_APP_ENV=production \
    VITE_API_BASE_URL="$API_BASE_URL" \
    VITE_WECHAT_LOGIN_ENABLED=true \
    VITE_H5_DEV_LOGIN_ENABLED=false \
    VITE_H5_PREVIEW_ENABLED=false \
    VITE_VIP_ENABLED=false \
    pnpm build:h5
  VITE_APP_ENV=staging \
    VITE_API_BASE_URL="$API_BASE_URL" \
    VITE_WECHAT_LOGIN_ENABLED=true \
    VITE_H5_DEV_LOGIN_ENABLED=false \
    VITE_H5_PREVIEW_ENABLED=false \
    VITE_VIP_ENABLED=false \
    pnpm build:mp-weixin
)

(
  cd "$DEPLOY_DIR"
  PROPERTY_APP_ENV_FILE="$ENV_FILE" ./build-images.sh
)

backend_image_ref="$(
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" config --format json |
    python3 -c 'import json, sys; config = json.load(sys.stdin); service = config["services"]["api"]; print(service.get("image") or config["name"] + "-api:latest")'
)"
backend_image_digest="$(docker image inspect --format '{{.Id}}' "$backend_image_ref")"
if [[ ! "$backend_image_digest" =~ ^sha256:[0-9a-f]{64}$ ]]; then
  echo "backend image digest is not an immutable sha256 id" >&2
  exit 1
fi
printf '%s\n' "$backend_image_digest" >"$release_record/backend-image-digest.txt"
chmod 600 "$release_record/backend-image-digest.txt"

"$DEPLOY_DIR/create_release_manifest.py" \
  --release-id "$release_id" \
  --backend-image-digest "$backend_image_digest" \
  --output "$release_record/manifest.json"

(
  cd "$DEPLOY_DIR"
  PROPERTY_APP_ENV_FILE="$ENV_FILE" ./preflight.sh
)

mkdir -p "$new_h5_dir"
cp -a "$DEPLOY_ROOT/frontend/dist/build/h5/." "$new_h5_dir/"
chmod -R a+rX "$new_h5_dir"

(
  cd "$DEPLOY_DIR"
  PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" \
    run --rm api /app/.venv/bin/alembic upgrade head
)
schema_changed=1

(
  cd "$DEPLOY_DIR"
  PROPERTY_APP_ENV_FILE="$ENV_FILE" docker compose --env-file "$ENV_FILE" \
    up -d postgres api outbox-worker export-worker
)

ready=0
for _ in $(seq 1 40); do
  if curl --fail --silent --max-time 3 "http://127.0.0.1:18000/api/v1/health/ready" >/dev/null; then
    ready=1
    break
  fi
  sleep 3
done
if [[ "$ready" -ne 1 ]]; then
  echo "API ready check failed" >&2
  exit 1
fi

if [[ -n "$previous_h5" ]]; then
  run_smoke
fi

switch_h5_current "$new_h5_dir"
h5_switched=1
run_smoke

trap - ERR
echo "PASS ci-release $release_id"
