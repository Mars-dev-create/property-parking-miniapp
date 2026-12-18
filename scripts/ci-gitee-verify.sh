#!/usr/bin/env bash
set -euo pipefail
set +o xtrace

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

forbidden_names=(
  DATABASE_URL
  WECHAT_APP_SECRET
  OPERATOR_HEALTH_TOKEN
  POSTGRES_PASSWORD
)
for name in "${forbidden_names[@]}"; do
  if [[ -n "${!name:-}" ]]; then
    echo "FAIL CI must not receive production secret ${name}" >&2
    exit 1
  fi
done

if [[ "${DATABASE_URL:-}" == *"joesix.cloud"* ]] ||
  [[ "${DATABASE_URL:-}" == *"119.91.95.151"* ]]; then
  echo "FAIL CI must not use the production database URL" >&2
  exit 1
fi

ensure_on_path() {
  local directory="$1"
  case ":$PATH:" in
    *":${directory}:"*) ;;
    *) export PATH="${directory}:$PATH" ;;
  esac
}

ensure_on_path "$HOME/.local/bin"
ensure_on_path "$HOME/.cargo/bin"

if ! command -v rg >/dev/null 2>&1 && ! command -v rg.exe >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    apt-get update
    apt-get install -y ripgrep
  else
    rg_archive="$(mktemp -d "${TMPDIR:-/tmp}/property-parking-rg.XXXXXX")"
    curl -fsSL \
      "https://github.com/BurntSushi/ripgrep/releases/download/14.1.1/ripgrep-14.1.1-x86_64-unknown-linux-musl.tar.gz" |
      tar -xz -C "$rg_archive"
    install -m 0755 "$rg_archive"/ripgrep-*/rg "$HOME/.local/bin/rg"
    rm -rf "$rg_archive"
  fi
fi

if ! command -v uv >/dev/null 2>&1; then
  curl -fsSL https://astral.sh/uv/install.sh | sh
  ensure_on_path "$HOME/.local/bin"
  ensure_on_path "$HOME/.cargo/bin"
fi

if ! command -v python3.12 >/dev/null 2>&1; then
  uv python install 3.12
  python_bin="$(uv python find 3.12)"
  mkdir -p "$HOME/.local/bin"
  ln -sfn "$python_bin" "$HOME/.local/bin/python3.12"
  ln -sfn "$python_bin" "$HOME/.local/bin/python3"
  ensure_on_path "$HOME/.local/bin"
fi

if ! command -v pnpm >/dev/null 2>&1; then
  if command -v corepack >/dev/null 2>&1; then
    corepack enable
    corepack prepare pnpm@11.5.1 --activate
  else
    echo "FAIL pnpm is required on the CI host" >&2
    exit 1
  fi
fi

(
  cd "$ROOT/frontend"
  pnpm install --frozen-lockfile
  if ! pnpm exec playwright install --with-deps chromium; then
    pnpm exec playwright install chromium
  fi
)

if command -v docker >/dev/null 2>&1; then
  postgres_name="${PROPERTY_H5_POSTGRES_CONTAINER:-property-parking-miniapp-postgres-1}"
  if docker inspect "$postgres_name" >/dev/null 2>&1; then
    if [[ "$(docker inspect -f '{{.State.Running}}' "$postgres_name")" != "true" ]]; then
      docker start "$postgres_name" >/dev/null
    fi
  else
    docker run -d \
      --name "$postgres_name" \
      --publish 127.0.0.1:5432:5432 \
      -e POSTGRES_USER=property_ci \
      -e POSTGRES_PASSWORD=property-ci-local-restore-only \
      postgres:16-bookworm >/dev/null
  fi
fi

./scripts/verify.sh --full

if ! command -v docker >/dev/null 2>&1; then
  echo "FAIL Docker is required to build production images in CI" >&2
  exit 1
fi

dummy_env="$(mktemp "${TMPDIR:-/tmp}/property-parking-ci-compose.XXXXXX")"
trap 'rm -f "$dummy_env"' EXIT
cp "$ROOT/deploy/self-hosted/.env.example" "$dummy_env"
chmod 600 "$dummy_env"

(
  cd "$ROOT/deploy/self-hosted"
  PROPERTY_APP_ENV_FILE="$dummy_env" docker compose --env-file "$dummy_env" config --quiet
  PROPERTY_APP_ENV_FILE="$dummy_env" ./build-images.sh
)

echo "PASS Gitee CI verification"
