#!/bin/sh
# Runs what CI runs: backend lint + migrations check + tests, frontend lint + build.
# Tests use SQLite unless DATABASE_URL points at PostgreSQL (CI uses Postgres 16).
set -e
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root/backend"
py=.venv/bin/python
[ -x "$py" ] || py=python3
ruff check --select F --exclude migrations,.venv .
DJANGO_DEBUG=1 $py manage.py makemigrations --check --dry-run >/dev/null
$py manage.py test tests --parallel 1
cd "$root/frontend"
npm run lint
npm run build
echo "All checks passed."
