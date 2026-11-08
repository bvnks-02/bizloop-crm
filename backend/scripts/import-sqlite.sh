#!/bin/sh
# Move data from an old SQLite install (e.g. the original academy deployment) into the production PostgreSQL stack.
#   ./scripts/import-sqlite.sh /path/to/old/db.sqlite3
# Run it ONCE on a fresh stack, before anyone uses it. The old file is copied, never modified.
set -e
OLD="$1"
[ -f "$OLD" ] || { echo "usage: $0 /path/to/db.sqlite3"; exit 1; }
cd "$(dirname "$0")/.."
COMPOSE="docker compose -f docker-compose.prod.yml"
WORK=$(mktemp -d)
cp "$OLD" "$WORK/old.sqlite3"

echo "1/4 Upgrading a copy of the old database to the current schema…"
docker run --rm -v "$WORK:/work" -e DJANGO_DEBUG=1 -e DATABASE_URL=sqlite:////work/old.sqlite3 \
  bizloop-crm-api:latest sh -c "python manage.py migrate --noinput -v0 && python manage.py dumpdata \
  --natural-foreign --indent 0 --exclude contenttypes --exclude auth.permission --exclude admin.logentry \
  --exclude sessions --exclude core.auditlog -o /work/data.json"

echo "2/4 Starting the database and creating the schema…"
$COMPOSE up -d db
$COMPOSE run --rm --no-deps api python manage.py migrate --noinput -v0

echo "3/4 Loading data…"
$COMPOSE run --rm --no-deps -v "$WORK:/work" api python manage.py loaddata /work/data.json

echo "4/4 Seeding defaults and starting everything…"
$COMPOSE run --rm --no-deps api python manage.py bootstrap
$COMPOSE up -d
rm -rf "$WORK"
echo "Done. Former superusers became CEOs; give everyone else their role in Team."
