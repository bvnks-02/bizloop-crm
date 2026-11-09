# Bizloop CRM

Internal CRM for Bizloop AI: every inquiry from DM to paid client, project delivery, company finance,
Telegram task digests and local voice input.

| Folder | What |
|--------|------|
| [`backend/`](backend/README.md) | Django 5.2 + REST API, PostgreSQL, scheduler, voice pipeline, Docker deployment |
| [`frontend/`](frontend/README.md) | React + Vite + Tailwind web app (English / Français / العربية) |
| `docs/` | Product decisions |
| `specs/`, `.specify/` | Spec Kit specifications, plan and project constitution |

## Quick start (production, fresh Ubuntu VPS)

```bash
cd backend
sudo ./scripts/setup-vps.sh --deploy crm.example.com   # or the server IP if you have no domain yet
```

This installs Docker and the essentials, downloads the voice models, creates `.env` with random secrets
(first CEO login saved to `/root/bizloop-credentials.txt`) and starts everything.
Without `--deploy` it only installs the essentials. To write `.env` yourself: `./scripts/init-env.sh`.

`--profile tls` gets an HTTPS certificate for `DOMAIN` automatically (required for the microphone and for secure logins).
Moving data from the old SQLite install: `./scripts/import-sqlite.sh /path/to/db.sqlite3`.

## Live

- App (HTTPS): https://bizloop-crm.vercel.app — web app on Vercel, `/api` proxied to the VPS
- VPS: `/opt/bizloop-crm`, reachable at http://app.alpha.openscaler.net:9185 (provider forwards 9185 → 80)
- Redeploy the web app: `frontend/scripts/deploy-vercel.sh` · update the VPS: rsync the repo, then `docker compose -f docker-compose.prod.yml --profile voice up -d --build` in `backend/`

## Development

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DJANGO_DEBUG=1 .venv/bin/python manage.py migrate && DJANGO_DEBUG=1 .venv/bin/python manage.py runserver
cd ../frontend && npm install && npm run dev          # http://localhost:5173
```

Tests: `cd backend && .venv/bin/python manage.py test tests --parallel 1` · Lint: `cd frontend && npm run lint`
