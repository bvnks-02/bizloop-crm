# Bizloop CRM API

All endpoints live under `/api/`. The full, always-current reference is the generated OpenAPI schema:
`/api/docs/` (Swagger UI) and `/api/schema/`. This page summarises conventions.

## Authentication

```
POST /api/auth/login/      {"username": "ceo" | "ceo@bizloop.dz", "password": "…"}  → {access, refresh}
POST /api/auth/refresh/    {"refresh": "…"} → {access, refresh}     (refresh tokens rotate)
GET  /api/auth/me/         current user, role and permission flags
PATCH /api/auth/me/        own name, email and preferences (not role)
POST /api/auth/change-password/
```

Send `Authorization: Bearer <access>` on every request. Login is rate-limited (10/minute). The legacy
`/api/token/` and `/api/token/refresh/` paths still work.

## Conventions

- Lists are paginated: `?page=2&page_size=50` (max 200) → `{count, next, previous, results}`.
- Search: `?search=…`; ordering: `?ordering=-created_at`; filters use field names (`?stage=WON`, `?status__in=TODO,DONE`,
  `?date__gte=2026-01-01`).
- Money is returned as decimal strings in DZD (`"20000.00"`). Send strings or numbers; never floats for math.
- `GET <list>/export/` streams CSV; `POST <list>/import/` (multipart `file`) imports CSV all-or-nothing.
- Every create/update/delete is written to the audit log. Financial records are voided, never deleted.
- `403` means your role may not do this; `400` returns field errors as `{field: [messages]}`.

## Resources

| Path | Notes |
|------|-------|
| `accounts/`, `contacts/`, `activities/` | CRM records. Activities with `due_at` become follow-up reminders |
| `contact-sources/`, `contact-statuses/`, `activity-statuses/` | Lookup lists |
| `leads/` · `leads/{id}/convert/` | Convert creates account + contact + deal |
| `deals/` · `deals/{id}/move/` · `deals/pipeline/` | Moving to `WON` creates the project; `LOST` needs `lost_reason` |
| `campaigns/`, `services/` | Attribution and price catalog |
| `quotes/` · `quotes/{id}/pdf/` · `quotes/{id}/to-invoice/` | Lines are nested: `lines: [{service, description, quantity, unit_price}]` |
| `invoices/` · `invoices/{id}/pdf/` · `invoices/{id}/void/` | Status `PARTIAL`/`PAID` is set from payments |
| `payments/` · `payments/{id}/void/` | A payment records income on the chosen money account |
| `projects/` · `projects/{id}/economics/` | Economics: finance roles only |
| `tasks/` · `tasks/board/` · `tasks/{id}/comments/` | `?mine=1`, `?overdue=1`; assignees may only change status/progress/blocker/links/description |
| `checklist-items/` | Project delivery checklist |
| `finance/accounts/`, `finance/categories/` | Money accounts list includes live `balance` |
| `finance/transactions/` · `…/transfer/` · `…/{id}/void/` · `…/{id}/receipt/` · `…/export-xlsx/` | No DELETE |
| `finance/recurring/`, `finance/budgets/` · `finance/budgets/status/` | |
| `finance/commissions/` · `…/{id}/pay/` | Pay = mark paid + create expense |
| `finance/reports/{summary,pnl,cashflow,categories,branches,acquisition,projects}/` | `?start=YYYY-MM-DD&end=YYYY-MM-DD` |
| `users/` · `users/mini/` · `audit-log/` | People (CEO manages, HR edits details); audit log is CEO-only |
| `notifications/` · `…/unread/` · `…/read-all/` | Own notifications |
| `search/?q=`, `dashboard/` | Role-aware |
| `voice/` (multipart `audio` or JSON `text`) · `voice/status/` · `voice/{id}/confirm/` | Returns a draft only |
| `health/` | Unauthenticated liveness check |

## Roles

| Role | Access |
|------|--------|
| CEO | Everything |
| Sales | Sales, quotes/invoices, full finance |
| COO | Reads sales; manages all projects and tasks |
| HR | Team details (not roles); reads all tasks |
| CTO / CMO / Head of AI | Sales and delivery in their own branch |
| Contributor | Own tasks, projects they belong to and those projects' clients |
