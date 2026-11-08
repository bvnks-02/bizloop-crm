# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Layout

One repository with two apps plus shared planning files:

- `backend/` — Django 5.2 + DRF API, PostgreSQL in production. See `backend/README.md` and `backend/AGENTS.md`.
- `frontend/` — React 18 + Vite + Tailwind SPA. See `frontend/README.md`.
- `.specify/memory/constitution.md` — project rules every change must follow (Spec Kit). `specs/` holds feature specs and the plan.
- `docs/bizloop-crm-discussion-notes.md` — product decisions made with the user; read before changing scope.

Production `backend/docker-compose.prod.yml` builds the web app from `../frontend`.

## Commands

Backend (`backend/`, venv in `.venv`):

```bash
DJANGO_DEBUG=1 .venv/bin/python manage.py runserver        # API on :8000, Swagger at /api/docs/
.venv/bin/python manage.py test tests --parallel 1           # full suite
.venv/bin/python manage.py test tests.test_permissions.TaskPermissionTests.test_hr_is_read_only   # single test
DJANGO_DEBUG=1 .venv/bin/python manage.py makemigrations
.venv/bin/python manage.py bootstrap                          # idempotent seed (+ CEO from BIZLOOP_CEO_* env)
.venv/bin/python manage.py run_scheduler                      # digests, reminders, recurring expenses, Telegram
```

Settings come only from environment variables (`.env.example`). Without `DJANGO_DEBUG=1`, `DJANGO_SECRET_KEY` is required; `manage.py test` sets a test key automatically.

Frontend (`frontend/`): `npm run dev` (proxies `/api` to :8000), `npm run lint` (must be clean, `--max-warnings 0`), `npm run build`. No frontend test runner.

Production: `cd backend && docker compose -f docker-compose.prod.yml up -d --build` (`--profile voice` adds the local whisper.cpp and llama.cpp models from `./models`, fetched by `scripts/download-voice-models.sh`).

## Backend architecture

- All routes are under `/api/` via one `DefaultRouter` in `simplecrm/urls.py`. Apps: `core` (profiles/roles, permissions, scoping, audit, CSV, search, dashboard), `crmapp` (accounts, contacts, activities, lookups), `sales`, `delivery`, `finance`, `notifications`, `voice`.
- **Permissions are server-side and two-layered**: `core/permissions.py` role classes gate each viewset by HTTP method; `core/scoping.py` filters querysets by role/branch (branch heads CTO/CMO/HEAD_AI see their branch; contributors see only their own tasks/projects). Finance (incl. quotes/invoices/payments) is CEO + SALES only. Every new endpoint needs a permission test.
- `core.audit.AuditMixin` wraps `perform_create/update/destroy` to write `AuditLog` diffs; viewsets supply `get_create_kwargs()` (creator fields) and `after_save()` (side effects such as notifications, deal WON → project).
- Money: `DecimalField(14,2)` DZD; all calculations (balances, P&L, commissions, CAC, runway, project margin) live in `finance/services.py`. Transactions are voided, never deleted; payments and commission payouts create linked transactions.
- `notifications.service.notify()` writes to a `Notification` table that is both the in-app inbox and the Telegram outbox; `run_scheduler` (`notifications/jobs.py`) flushes it and runs digests at `DIGEST_TIMES`.
- Voice: `voice/engine.py` (ffmpeg → whisper.cpp `/inference`, then llama.cpp `/v1/chat/completions` with a JSON schema, falling back to regex rules) and `voice/resolve.py` (names → ids). It returns drafts only.
- Model fields keep the legacy mixed naming in `crmapp` (`createdBy`, `createdAt`, `isActive`); newer apps use snake_case.
- Performance rule: list endpoints use `select_related`/annotations; `tests/test_platform.py::QueryCountTests` fails on N+1.

## Frontend architecture

- `src/main.jsx` providers: TanStack Query → I18n → Toast → Auth; `App.jsx` lazy-loads every page and guards routes with `RequireAuth` plus `Gate perm=…` using `user.permissions` from `/api/auth/me/`.
- Data access: `lib/api.js` (JWT in localStorage, auto refresh, `download()` for PDFs/CSV/receipts) and `lib/hooks.js` (`useList`, `useItem`, `useSave(fn, invalidatePrefixes)`; cache keys start with the API path, so invalidation is by path prefix).
- Forms are config-driven: field configs in `lib/forms.js` (`useForms()`), rendered by `components/ui/Form.jsx` (`FormModal`, field types incl. `remote` search-select, `money`, `multiselect`, `file`). On create, empty optional fields are omitted so the API applies defaults.
- `components/QuickAdd.jsx` provides `useQuickAdd()(kind, initial)` to open any create form from anywhere; `DataTable` handles search/filters/pagination/CSV for list pages.
- Enums and labels mirror backend choices in `lib/choices.js`; UI strings go through `t()` from `lib/i18n.jsx` (English keys, FR/AR dictionaries, Arabic switches `dir="rtl"` — use logical classes like `ms-`, `ps-`, `start-`).
- Tailwind tokens: `brand`, `amber`, `midnight`, `ink-50…950`, `font-display`; dark mode via the `dark` class.
