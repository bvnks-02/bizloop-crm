# Implementation Plan: Bizloop Production CRM (features 002–007)

**Created**: 2026-11-08 · **Spec inputs**: `docs/bizloop-crm-discussion-notes.md`, `specs/001-existing-crm-baseline/spec.md`
**Mode**: the user set the goal "finish the Bizloop CRM and make it production ready" and asked
for autonomous execution, so 002–007 are planned together here.

## Scope

| # | Feature | Contents |
|---|---------|----------|
| 002 | Foundation | Real JWT login, user profiles + roles, server-enforced permission matrix, audit log, safe deletes (archive / void), FR/AR/EN with RTL, DZD money, global search, CSV import/export, dashboard API, Bizloop branding |
| 003 | Sales | Campaigns, leads inbox with source attribution, lead → deal conversion, deal pipeline (kanban), service catalog, quotes (PDF), invoices (PDF), payments |
| 004 | Delivery | Projects (one accountable owner, members, checklist, post-mortem), tasks (Backlog → To Do → In Progress → Review → Done, Blocked; Urgent/High/Normal; progress; blockers) |
| 005 | Finance (CEO + Sales) | Money accounts, capital, transactions (income, expense, capital in/out, transfers), categories, receipts, recurring expenses, budgets, commissions (paid → expense), reports (P&L, cash flow, by category, by branch, project profitability, CAC, runway), XLSX export |
| 006 | Notifications | In-app notification outbox, Telegram linking via bot `/start <code>`, 10:00 / 16:00 digests (personal, COO global, HR workload), instant alerts on assignment and blockers |
| 007 | Voice | English speech → text (local whisper.cpp server) → structured draft (local llama.cpp server, Qwen2.5-1.5B-Instruct, JSON-schema output) → user confirms; rule-based fallback when the language model is off |

## Technical Context

- Backend: Python 3.12, Django 5.2 LTS (upgrade from 4.2, which reached end of life in April 2026), DRF, SimpleJWT, drf-spectacular, django-filter.
- Database: PostgreSQL 16 in production; SQLite for local tests.
- Frontend: React 18, Vite 5, Tailwind 3, react-router 7, TanStack Query for caching and request de-duplication.
- Deployment: Docker Compose. Services: `db` (Postgres), `api` (gunicorn), `scheduler` (management-command loop), `web` (nginx serving the built SPA and proxying `/api`), plus an optional `voice` profile (`whisper`, `llm`).
- Time zone: Africa/Algiers. Currency: DZD as `Decimal(14,2)`.

## Constitution Check

| Principle | How it is met |
|---|---|
| I. Server-enforced permissions | `core.permissions` role matrix applied on every viewset; queryset scoping per role and branch; tests per role |
| II. Exact money | `DecimalField(14,2)` everywhere; aggregates with `Sum` on decimals; no floats in the API (amounts serialized as strings) |
| III. One owner | `owner` FK is required on Lead, Deal, Project and Task; reassignment is audited |
| IV. Traceable | `AuditedModelViewSet` writes before/after diffs; financial transactions are voided, never deleted |
| V. Human-confirmed AI | Voice endpoints return drafts only; saving goes through the normal create endpoints from a form the user confirms |
| VI. Tested backend | Django test suite covering permissions, money calculations, state transitions and query counts |
| VII. Lean hosting | Roughly 1 GB Postgres, 0.6 GB API (3 workers), 0.2 GB scheduler, 50 MB nginx, about 1 GB whisper base.en, about 1.5 GB Qwen2.5-1.5B-Instruct Q4_K_M (Apache-2.0; the 3B model's license restricts commercial use); container limits total about 7 GB of the 12 GB |
| VIII. Performance | `select_related` / `prefetch_related` plus annotations; query-count tests; pagination; database indexes on filter fields; trigram indexes for search on Postgres; route-level code splitting; gzip and long-lived caching in nginx |

## Permission Matrix (roles: CEO, COO, HR, CTO, CMO, HEAD_AI, SALES, CONTRIBUTOR)

| Area | Read | Write |
|---|---|---|
| Accounts / contacts / activities | everyone except CONTRIBUTOR (contributors: accounts and contacts of their projects) | CEO, COO, SALES, branch heads; delete: CEO |
| Leads, deals, campaigns | CEO, SALES, COO; branch heads limited to their branch | CEO, SALES; branch heads on their own branch's deals |
| Services catalog | everyone | CEO, SALES |
| Quotes, invoices, payments | CEO, SALES (finance roles) | CEO, SALES |
| Projects / tasks | CEO, COO, HR: all; branch heads: their branch; others: projects they are a member of and tasks assigned to them | CEO, COO, branch heads (their branch), project owner; assignees update status, progress and blockers |
| Finance | CEO, SALES | CEO, SALES |
| Users / profiles | everyone reads the directory | CEO all; HR edits profiles but not roles |
| Audit log | CEO | none |

Branch heads: CTO → Engineering, CMO → Media & Marketing, HEAD_AI → AI.

## Project Structure

```
backend/
  simplecrm/        settings (env-driven), urls
  core/             Profile, roles, permissions, AuditLog, audit mixin, search, dashboard, CSV utils
  crmapp/           Account, Contact, Activity, lookups (existing, extended)
  sales/            Campaign, Lead, Deal, Service, Quote(+lines), Invoice(+lines), Payment, PDF
  delivery/         Project, ChecklistItem, Task
  finance/          MoneyAccount, Category, Transaction, RecurringExpense, Budget, Commission, reports
  notifications/    Notification outbox, Telegram client, digests, scheduler command
  voice/            transcribe / extract endpoints, VoiceLog
frontend/src/
  api/ i18n/ components/ pages/ hooks/
deploy/             nginx.conf, docker-compose.prod.yml, voice model download script
```
