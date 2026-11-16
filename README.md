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
- Redeploy the web app: `API_ORIGIN=https://<vps-domain> frontend/scripts/deploy-vercel.sh` (refuses an `http://` origin) · update the VPS: rsync the repo, then `docker compose -f docker-compose.prod.yml --profile voice up -d --build` in `backend/`

### Moving to HTTPS on the VPS (audit step 0.2, not done yet)

The plain-HTTP port 9185 carries logins and tokens between Vercel and the VPS. Target (decision D3): serve
everything from the VPS behind Caddy.

1. Point a domain (A record) at the VPS; open 80 and 443; ask the provider to drop the 9185 forward.
2. In `backend/.env`: `DOMAIN=<domain>`, `HTTP_BIND=127.0.0.1`, `HTTP_PORT=8080`, `BEHIND_PROXY=1`,
   `APP_PUBLIC_URL=https://<domain>`, `DJANGO_ALLOWED_HOSTS=<domain>`,
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://<domain>`, `DJANGO_SECURE_SSL_REDIRECT=1`, `DJANGO_HSTS_SECONDS=31536000`
   (`scripts/init-env.sh <domain>` writes the same values on a fresh install).
3. `docker compose -f docker-compose.prod.yml --profile tls --profile voice up -d --build`.
4. Check: `curl -sI http://<domain>` answers 308 to HTTPS; `docker compose exec api python manage.py check --deploy`
   shows no `bizloop.W001`; a Telegram link opens on `https://`.

`BEHIND_PROXY=1` makes nginx trust `X-Forwarded-Proto` from Caddy; leave it `0` whenever nginx faces the
internet directly, otherwise a client can claim HTTPS. The SPA pages carry a Content-Security-Policy
(`frontend/nginx/csp.conf`, mirrored in `frontend/vercel.json`); a new external script or font origin must be
added to both.

## Development

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
DJANGO_DEBUG=1 .venv/bin/python manage.py migrate && DJANGO_DEBUG=1 .venv/bin/python manage.py runserver
cd ../frontend && npm install && npm run dev          # http://localhost:5173
```

Tests: `cd backend && .venv/bin/python manage.py test tests --parallel 1` · Lint: `cd frontend && npm run lint`
