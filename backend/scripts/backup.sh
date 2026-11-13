#!/bin/sh
# Nightly backup of the production stack (audit step 0.3, B1-02). Run from backend/ on the VPS:
#   ./scripts/backup.sh
# setup-vps.sh installs it in /etc/cron.d/bizloop-backup (02:30 every night).
#
# Writes backups/<YYYY-MM-DD-HHMM>/ with:
#   db.dump        pg_dump custom format (restore with scripts/restore.sh)
#   media.tar.gz   the media volume (receipts and uploads)
#   SHA256SUMS
# Keeps BACKUP_KEEP_DAYS days (default 21) and copies the folder off the server when BACKUP_REMOTE is set
# in .env: an rsync target such as backup@nas.example:/srv/bizloop (SSH key auth, no password prompt).
# Without BACKUP_REMOTE the run still saves locally but exits 2, so the cron mail and the status file show
# that the server is the only copy.
set -eu
cd "$(dirname "$0")/.."
COMPOSE=${COMPOSE:-docker compose -f docker-compose.prod.yml}
# Read only our keys: .env is not shell syntax (values may contain spaces).
envval() { { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1 | sed 's/^["'\'']//; s/["'\'']$//'; } || true; }
BACKUP_KEEP_DAYS=${BACKUP_KEEP_DAYS:-$(envval BACKUP_KEEP_DAYS)}
BACKUP_REMOTE=${BACKUP_REMOTE:-$(envval BACKUP_REMOTE)}
KEEP=${BACKUP_KEEP_DAYS:-21}
ROOT=${BACKUP_DIR:-backups}
STAMP=$(date +%F-%H%M)
OUT="$ROOT/$STAMP"
STATUS="$ROOT/LAST_STATUS"

fail() { echo "$(date -Is) FAILED $STAMP: $1" | tee "$STATUS" >&2; rm -rf "$OUT"; exit 1; }

umask 077
mkdir -p "$OUT"

# Database: custom format so single tables can be restored, and checked below with pg_restore --list.
$COMPOSE exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner' > "$OUT/db.dump" \
  || fail "pg_dump"
$COMPOSE exec -T db pg_restore --list < "$OUT/db.dump" | grep -q 'TABLE DATA' || fail "dump has no table data"

# Media: read through the api container, which mounts the volume at /data/media.
$COMPOSE run --rm --no-deps -T --entrypoint tar api -C /data/media -czf - . > "$OUT/media.tar.gz" \
  || fail "media tar"
gzip -t "$OUT/media.tar.gz" || fail "media archive is corrupt"

(cd "$OUT" && sha256sum db.dump media.tar.gz > SHA256SUMS)

# Retention: whole dated folders older than KEEP days.
find "$ROOT" -mindepth 1 -maxdepth 1 -type d -name '20*' -mtime +"$KEEP" -exec rm -rf {} +

SIZE=$(du -sh "$OUT" | cut -f1)
if [ -z "${BACKUP_REMOTE:-}" ]; then
  echo "$(date -Is) LOCAL-ONLY $STAMP ($SIZE): set BACKUP_REMOTE in .env to copy off the server" | tee "$STATUS" >&2
  exit 2
fi
rsync -a --delete -e "ssh -o BatchMode=yes" "$ROOT/" "$BACKUP_REMOTE/" --exclude LAST_STATUS || fail "rsync to $BACKUP_REMOTE"
echo "$(date -Is) OK $STAMP ($SIZE) copied to $BACKUP_REMOTE" | tee "$STATUS"
