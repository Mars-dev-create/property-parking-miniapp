#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
POSTGRES_CONTAINER="${PROPERTY_H5_POSTGRES_CONTAINER:-property-parking-miniapp-postgres-1}"
SOURCE_DATABASE="property_parking_h5_restore_source"
RESTORE_DATABASE="property_parking_h5_restore_drill"
DRILL_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/property-parking-restore-drill.XXXXXX")"
BACKUP_FILE="$DRILL_ROOT/property-parking.dump"
trap 'rm -rf "$DRILL_ROOT"' EXIT

for command_name in docker uv; do
  command -v "$command_name" >/dev/null 2>&1 || {
    echo "FAIL $command_name is required for the local restore drill" >&2
    exit 1
  }
done

if [[ "$SOURCE_DATABASE" != "property_parking_h5_restore_source" ]] ||
  [[ "$RESTORE_DATABASE" != "property_parking_h5_restore_drill" ]]; then
  echo "FAIL restore drill database names are not the fixed local-only names" >&2
  exit 1
fi
if ! docker inspect "$POSTGRES_CONTAINER" >/dev/null 2>&1; then
  echo "FAIL local PostgreSQL container not found: $POSTGRES_CONTAINER" >&2
  exit 1
fi
if [[ "$(docker inspect -f '{{.State.Running}}' "$POSTGRES_CONTAINER")" != "true" ]]; then
  docker start "$POSTGRES_CONTAINER" >/dev/null
fi
if [[ "$(docker inspect -f '{{.Config.Image}}' "$POSTGRES_CONTAINER")" != postgres:* ]]; then
  echo "FAIL restore drill requires a local postgres container" >&2
  exit 1
fi

port_bindings="$(docker port "$POSTGRES_CONTAINER" 5432/tcp)"
if [[ -z "$port_bindings" ]] ||
  grep -Ev '^(127\.0\.0\.1|\[::1\]):[0-9]+$' <<<"$port_bindings" | grep -q .; then
  echo "FAIL PostgreSQL must be exposed only on loopback for the restore drill" >&2
  exit 1
fi
host_port="$(sed -nE 's/^127\.0\.0\.1:([0-9]+)$/\1/p' <<<"$port_bindings" | head -1)"
if [[ -z "$host_port" ]]; then
  echo "FAIL restore drill requires an IPv4 loopback PostgreSQL binding" >&2
  exit 1
fi

postgres_user="$(docker exec "$POSTGRES_CONTAINER" printenv POSTGRES_USER)"
postgres_password="$(docker exec "$POSTGRES_CONTAINER" printenv POSTGRES_PASSWORD)"
if [[ -z "$postgres_user" || -z "$postgres_password" ]]; then
  echo "FAIL local PostgreSQL development credentials are unavailable" >&2
  exit 1
fi
encoded_password="$(
  DB_PASSWORD="$postgres_password" uv run --directory "$BACKEND_DIR" python -c \
    'import os, urllib.parse; print(urllib.parse.quote(os.environ["DB_PASSWORD"], safe=""))'
)"
source_url="postgresql+asyncpg://${postgres_user}:${encoded_password}@127.0.0.1:${host_port}/${SOURCE_DATABASE}"

for database_name in "$SOURCE_DATABASE" "$RESTORE_DATABASE"; do
  docker exec "$POSTGRES_CONTAINER" dropdb --if-exists --force -U "$postgres_user" "$database_name"
  docker exec "$POSTGRES_CONTAINER" createdb -U "$postgres_user" -O "$postgres_user" "$database_name"
done

(
  cd "$BACKEND_DIR"
  DATABASE_URL="$source_url" uv run alembic upgrade head >/dev/null
)

docker exec "$POSTGRES_CONTAINER" psql -U "$postgres_user" -d "$SOURCE_DATABASE" \
  -v ON_ERROR_STOP=1 -c \
  "INSERT INTO user_profiles (
      id, wechat_openid_hash, wechat_openid_ciphertext, nickname, status
    ) VALUES (
      '11111111-1111-4111-8111-111111111111',
      repeat('a', 64), decode('726573746f72652d6472696c6c', 'hex'),
      '本地恢复演练用户', 'active'
    );
    INSERT INTO tenants (id, name, owner_user_id, status) VALUES (
      '22222222-2222-4222-8222-222222222222', '本地恢复演练物业',
      '11111111-1111-4111-8111-111111111111', 'active'
    );
    INSERT INTO communities (id, tenant_id, name, city_code, status) VALUES (
      '33333333-3333-4333-8333-333333333333',
      '22222222-2222-4222-8222-222222222222', '本地恢复演练小区', '110000', 'active'
    );" >/dev/null

umask 077
docker exec "$POSTGRES_CONTAINER" pg_dump -U "$postgres_user" -d "$SOURCE_DATABASE" \
  --format=custom --no-owner --no-privileges >"$BACKUP_FILE"
test -s "$BACKUP_FILE"

docker exec -i "$POSTGRES_CONTAINER" pg_restore -U "$postgres_user" \
  -d "$RESTORE_DATABASE" --no-owner --no-privileges --exit-on-error <"$BACKUP_FILE"

code_head="$(cd "$BACKEND_DIR" && uv run alembic heads | awk 'NR == 1 {print $1}')"
signature_query="SELECT 'alembic=' || version_num FROM alembic_version
UNION ALL SELECT 'users=' || count(*)::text FROM user_profiles
UNION ALL SELECT 'tenants=' || count(*)::text FROM tenants
UNION ALL SELECT 'communities=' || count(*)::text FROM communities
UNION ALL SELECT 'plans=' || count(*)::text FROM plans
UNION ALL SELECT 'roles=' || count(*)::text FROM roles
UNION ALL SELECT 'sentinel=' || md5(concat_ws('|', u.nickname, t.name, c.name, c.city_code))
  FROM user_profiles u
  JOIN tenants t ON t.owner_user_id = u.id
  JOIN communities c ON c.tenant_id = t.id
  WHERE u.id = '11111111-1111-4111-8111-111111111111'
ORDER BY 1;"

source_signature="$(
  docker exec "$POSTGRES_CONTAINER" psql -At -U "$postgres_user" \
    -d "$SOURCE_DATABASE" -v ON_ERROR_STOP=1 -c "$signature_query"
)"
restore_signature="$(
  docker exec "$POSTGRES_CONTAINER" psql -At -U "$postgres_user" \
    -d "$RESTORE_DATABASE" -v ON_ERROR_STOP=1 -c "$signature_query"
)"
if [[ "$source_signature" != "$restore_signature" ]]; then
  echo "FAIL restored database counts or checksum differ from the source" >&2
  exit 1
fi
if ! grep -qx "alembic=${code_head}" <<<"$restore_signature"; then
  echo "FAIL restored migration head does not match source code head" >&2
  exit 1
fi

backup_size="$(wc -c <"$BACKUP_FILE" | tr -d ' ')"
echo "PASS local PostgreSQL backup/restore drill"
echo "migration_head=$code_head backup_bytes=$backup_size"
echo "$restore_signature"

for database_name in "$SOURCE_DATABASE" "$RESTORE_DATABASE"; do
  docker exec "$POSTGRES_CONTAINER" dropdb --if-exists --force -U "$postgres_user" "$database_name"
done
