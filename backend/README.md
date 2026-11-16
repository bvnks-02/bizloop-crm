# Bizloop CRM — backend

Internal CRM for Bizloop: leads and deals, quotes and invoices, projects and tasks, company finance,
Telegram digests and local voice input. Django 5.2 + Django REST Framework + PostgreSQL.
The web app lives in the sibling repository `../frontend`.

## What it does

| Area | Features |
|------|----------|
| CRM | Accounts, contacts, activity timeline (calls, WhatsApp, meetings, notes), follow-up reminders, CSV import/export |
| Sales | Leads inbox with source and campaign attribution, one-click lead → account + contact + deal, deal pipeline (kanban), service catalog, quotes and invoices (PDF), partial payments |
| Delivery | Projects with one accountable owner, members, delivery checklist, post-mortem; tasks Backlog → To Do → In Progress → Review → Done (+ Blocked), priorities, comments |
| Finance (CEO + Sales only) | Money accounts and company capital, income/expenses/capital movements/transfers, receipts, recurring expenses, budgets with alerts, commissions (paying creates an expense), P&L, cash flow, spend by category, branch margins, project profitability, cost per client won, runway, Excel export |
| Team | Roles (CEO, COO, HR, CTO, CMO, Head of AI, Sales, Contributor), branches, audit log of every change |
| Notifications | In-app notifications, Telegram digests at 10:00 and 16:00 (personal, COO global, HR workload), instant alerts for assignments and blockers |
| Voice | English speech → text (local whisper.cpp) → draft form (local llama.cpp) → user confirms. Nothing is saved without confirmation |

Permissions are enforced by the API (`core/permissions.py`, `core/scoping.py`); the UI only hides what the API refuses.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export DJANGO_DEBUG=1
.venv/bin/python manage.py migrate
BIZLOOP_CEO_USERNAME=ceo BIZLOOP_CEO_PASSWORD='choose-a-password' .venv/bin/python manage.py bootstrap
.venv/bin/python manage.py runserver          # API on :8000, docs at /api/docs/
.venv/bin/python manage.py run_scheduler      # optional: digests, reminders, recurring expenses
```

Then run the web app: `cd ../frontend && npm install && npm run dev` (http://localhost:5173, proxies `/api` to :8000).

Tests (permissions, money math, flows, query counts, digests, voice):

```bash
.venv/bin/python manage.py test tests --parallel 1
.venv/bin/python manage.py test tests.test_sales_finance.FinanceTests.test_capital_balances_and_transfers   # single test
```

## Production (one server, 12 GB RAM)

```bash
# run from backend/ (the compose file builds ../frontend)
cp .env.example .env              # set secrets, domain, CEO account, Telegram bot
docker compose -f docker-compose.prod.yml up -d --build
# optional local voice models (~1.3 GB download, ~3 GB RAM):
./scripts/download-voice-models.sh
docker compose -f docker-compose.prod.yml --profile voice up -d --build
```

Services: `db` (PostgreSQL 16), `api` (gunicorn), `scheduler` (background jobs), `web` (nginx serving the app and proxying
`/api`), and with `--profile voice`: `whisper` (whisper.cpp base.en) and `llm` (llama.cpp, Qwen2.5-1.5B-Instruct Q4, Apache-2.0).
**HTTPS is required in production**: browsers only allow voice recording on HTTPS, and logins must not travel in clear text.
Either add `--profile tls` (Caddy gets a Let's Encrypt certificate for `DOMAIN`; set `HTTP_BIND=127.0.0.1` and `HTTP_PORT=8080`
so Caddy owns ports 80/443) or put your existing reverse proxy in front of the `web` container. Then set
`DJANGO_SECURE_SSL_REDIRECT=1` and `DJANGO_HSTS_SECONDS=31536000`.

### Moving data from the old SQLite install

```bash
./scripts/import-sqlite.sh /path/to/old/db.sqlite3   # on a fresh stack, once
```

It upgrades a copy of the old database to the current schema, loads it into PostgreSQL, and makes former superusers CEOs.
Assign everyone else's role in **Team** afterwards.

The `api` container runs migrations, `collectstatic` and `bootstrap` (default categories, services, lookups and the first
CEO from `BIZLOOP_CEO_*`) on every start. All three are idempotent. The first CEO must choose a new password at first
sign-in; then delete `BIZLOOP_CEO_PASSWORD` from `.env`.

Accounts and sign-in:

- New accounts and passwords reset from **Team** must be replaced by their owner at the next sign-in.
- Changing a password, deactivating someone, or **Settings → Sign out everywhere** ends every open session at once.
- Five failed sign-ins within 15 minutes lock that login for 15 minutes. Every attempt is in the audit log with its IP.
- If the only CEO is locked out or forgot the password:
  `docker compose -f docker-compose.prod.yml exec api python manage.py reset_login <username>` prints a one-time
  password, ends that person's sessions and clears the lockout.

Backups: `scripts/backup.sh` (database + media, nightly via `/etc/cron.d/bizloop-backup`, copied off the server to
`BACKUP_REMOTE`) and `scripts/restore.sh <folder>`. Procedure and drill log: `../docs/backups.md`.

### Telegram

1. Create a bot with @BotFather, put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_BOT_USERNAME` in `.env`.
2. Each person opens **Settings → Connect Telegram** and presses Start in the bot. The scheduler links the chat.
3. Digests go out at `DIGEST_TIMES` (default `10:00,16:00`, Africa/Algiers), skipping `DIGEST_SKIP_WEEKDAYS` (default Friday and Saturday).
4. To test the bot right away: `docker compose -f docker-compose.prod.yml exec api python manage.py send_digests`.

## Layout

```
simplecrm/      settings (env-driven), URLs (everything under /api/)
core/           profiles & roles, permissions, scoping, audit log, CSV import/export, search, dashboard, bootstrap
crmapp/         accounts, contacts, activities, lookup lists
sales/          campaigns, leads, deals, services, quotes, invoices, payments, PDF rendering
delivery/       projects, checklist, tasks, comments
finance/        money accounts, categories, transactions, recurring, budgets, commissions; services.py holds all money math
notifications/  notification outbox, Telegram client, digests, run_scheduler
voice/          transcribe (whisper.cpp) → extract (llama.cpp or rules) → draft
tests/          API test suite
docker/         entrypoint, whisper.cpp image
```

API reference: `/api/docs/` (Swagger, admin users in production) and `API_DOCUMENTATION.md`.
