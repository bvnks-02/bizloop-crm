#!/bin/sh
set -e

case "$1" in
  api)
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput -v0
    python manage.py bootstrap
    exec gunicorn simplecrm.wsgi:application \
      --bind 0.0.0.0:8000 \
      --workers "${GUNICORN_WORKERS:-3}" \
      --threads "${GUNICORN_THREADS:-2}" \
      --timeout "${GUNICORN_TIMEOUT:-90}" \
      --max-requests 1000 --max-requests-jitter 100 \
      --access-logfile - --error-logfile -
    ;;
  scheduler)
    # Wait for the api container to finish migrations.
    until python manage.py migrate --check >/dev/null 2>&1; do sleep 3; done
    exec python manage.py run_scheduler
    ;;
  *)
    exec "$@"
    ;;
esac
