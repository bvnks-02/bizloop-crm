#!/bin/sh
# Restore a backup made by scripts/backup.sh. Run from backend/:
#   ./scripts/restore.sh backups/2026-11-13-0230
# It REPLACES the database and the media volume of the stack in this folder. Intended for a fresh stack
# (new server, or a restore drill on a copy); on the live server stop and think first.
# Steps: verify checksums, stop api/scheduler, recreate the database, pg_restore, unpack media, start again.
set -eu
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose -f docker-compose.prod.yml}
DIR=${1:?Usage: $0 <backup folder>}
[ -f "$DIR/db.dump" ] && [ -f "$DIR/media.tar.gz" ] || { echo "No db.dump/media.tar.gz in $DIR" >&2; exit 1; }
(cd "$DIR" && sha256sum -c SHA256SUMS) || { echo "Checksum mismatch, not restoring." >&2; exit 1; }

if [ "${RESTORE_YES:-}" != 1 ]; then
  printf 'This replaces the database and media of this stack with %s. Type RESTORE to continue: ' "$DIR"
  read -r answer
  [ "$answer" = RESTORE ] || { echo "Cancelled."; exit 1; }
fi

$COMPOSE up -d db
$COMPOSE stop api scheduler 2>/dev/null || true
until $COMPOSE exec -T db sh -c 'pg_isready -U "$POSTGRES_USER" -d postgres' >/dev/null 2>&1; do sleep 2; done

$COMPOSE exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB" &&
                           createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
$COMPOSE exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --exit-on-error' < "$DIR/db.dump"

$COMPOSE run --rm --no-deps -T --entrypoint sh api -c 'find /data/media -mindepth 1 -delete && tar -C /data/media -xzf -' \
  < "$DIR/media.tar.gz"

$COMPOSE up -d api scheduler
echo "Restored $DIR. Log in, open a recent invoice and a receipt, then write the drill down in docs/backups.md."
