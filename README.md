# Bizloop CRM

Internal CRM for Bizloop AI: every inquiry from DM to paid client, project delivery, company finance,
Telegram task digests and local voice input.

| Folder | What |
|--------|------|
| [`backend/`](backend/README.md) | Django 5.2 + REST API, PostgreSQL, scheduler, voice pipeline, Docker deployment |
| [`frontend/`](frontend/README.md) | React + Vite + Tailwind web app (English / Français / العربية) |
| `docs/` | Product decisions |
| `specs/`, `.specify/` | Spec Kit specifications, plan and project constitution |

## Quick start (production, one server)

```bash
cd backend
cp .env.example .env                      # domain, secrets, first CEO, Telegram bot
./scripts/download-voice-models.sh        # optional: local voice models (~1.3 GB)
docker compose -f docker-compose.prod.yml --profile tls --profile voice up -d --build
```

`--profile tls` gets an HTTPS certificate for `DOMAIN` automatically (required for the microphone and for secure logins).
Moving data from the old SQLite install: `./scripts/import-sqlite.sh /path/to/db.sqlite3`.

## Development

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DJANGO_DEBUG=1 .venv/bin/python manage.py migrate && DJANGO_DEBUG=1 .venv/bin/python manage.py runserver
cd ../frontend && npm install && npm run dev          # http://localhost:5173
```

Tests: `cd backend && .venv/bin/python manage.py test tests --parallel 1` · Lint: `cd frontend && npm run lint`
