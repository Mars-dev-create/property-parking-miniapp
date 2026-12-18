#!/usr/bin/env bash
set -euo pipefail

DEPLOY_ROOT="/opt/property-parking"
DEPLOY_DIR="$DEPLOY_ROOT/deploy/self-hosted"
BACKUP_DIR="$DEPLOY_ROOT/backups"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"

cd "$DEPLOY_DIR"
mkdir -p "$BACKUP_DIR"
umask 077

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$BACKUP_DIR/property_parking_${timestamp}.sql.gz"

docker compose exec -T postgres \
  sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' |
  gzip -9 > "$target"

find "$BACKUP_DIR" -type f -name 'property_parking_*.sql.gz' \
  -mtime "+$RETENTION_DAYS" -delete

test -s "$target"
