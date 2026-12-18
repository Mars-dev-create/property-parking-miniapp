#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT/frontend"
OUTPUT_ROOT="${PROPERTY_PRODUCTION_AUDIT_OUTPUT_ROOT:-${TMPDIR:-/tmp}/property-parking-production-security-audit}"

for command_name in pnpm rg find; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "FAIL $command_name is required for production security verification" >&2
    exit 1
  }
done

case "$OUTPUT_ROOT" in
  /tmp/property-parking-*|/private/tmp/property-parking-*|/var/folders/*/property-parking-*) ;;
  *)
    echo "FAIL production audit output must use an explicit property-parking temp path" >&2
    exit 1
    ;;
esac

cd "$FRONTEND_DIR"

# Deliberately enable the development flag. A production build must still tree-shake the entry.
export VITE_APP_ENV=production
export VITE_DEV_LOGIN_ENABLED=true
export VITE_WECHAT_LOGIN_ENABLED=true
export VITE_API_BASE_URL=https://api.property-parking.invalid/api/v1

pnpm build:h5 --outDir "$OUTPUT_ROOT/h5"
pnpm build:mp-weixin:raw --outDir "$OUTPUT_ROOT/mp-weixin"

if find "$OUTPUT_ROOT" -type f -name '*.map' -print -quit | grep -q .; then
  echo "FAIL source map found in production output" >&2
  exit 1
fi

if rg -a -n 'sourceMappingURL=' "$OUTPUT_ROOT"; then
  echo "FAIL source map reference found in production output" >&2
  exit 1
fi

if rg -a -n \
  'owner_pro|resident_101|new_owner|new_member|new_team_member|H5_DEV_LOGIN|H5_DEV_AUTH|开发身份登录|本地开发会话|以该身份登录|development-personas' \
  "$OUTPUT_ROOT"; then
  echo "FAIL development identity or debug material leaked into production output" >&2
  exit 1
fi

if rg -a -n \
  'http://(127\.0\.0\.1|localhost)(:[0-9]+)?|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|AKID[A-Za-z0-9]{13,}|gh[pousr]_[A-Za-z0-9]{20,}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----' \
  "$OUTPUT_ROOT"; then
  echo "FAIL local endpoint or common credential pattern found in production output" >&2
  exit 1
fi

echo "PASS production H5/mp-weixin security boundary"
