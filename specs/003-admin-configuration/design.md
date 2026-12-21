# Design: Admin configuration (settings registry) and MCP integration

**Folder**: `specs/003-admin-configuration/`
**Created**: 2026-12-16
**Status**: Draft, awaiting user approval
**Input**: conversation of 2026-12-16; PR #2 (Houdaifa, `feat/mcp-server`); `.specify/memory/constitution.md` v1.2.0

Legend: **[USER]** decided by the user · **[CLAUDE]** Claude's call, open to correction · **[OPEN]** user must decide.

---

## 1. Intent

**[USER]** "Flexible" means: *features can be changed easily by the admin*, from inside the app, without a developer
or a redeploy. The user wants all four kinds of change:

1. Turn modules on/off and edit who can do what (roles × capabilities).
2. Edit the lists: deal stages, task statuses, lead sources, priorities, etc.
3. Custom fields that the admin adds to records.
4. Automations ("when X happens, do Y").

**[USER]** Build it inside the existing Django backend as a *settings registry* (approach A below). No rewrite (the
user asked about Rust; rejected in §4).

**[USER]** Houdaifa's MCP server (PR #2) is part of this work: agents should see the same configuration the app does.

**[USER]** Decisions of 2026-12-16 (§12): the admin is **CEO + HR**; the admin may **create new roles**, **add new
branches**, and **grant finance access to any role** (requires a constitution amendment, §10 and §14).

**[USER]** Bizloop Mail must be flexible too: "creating emails by the CEO etc." Read as **[CLAUDE]**: the admin creates
and manages mail addresses, who can use them, aliases, signatures and templates from Settings, without a developer
(§8b).

Today the same facts live in four places: Django models/views, `frontend/src/lib/choices.js`, `frontend/src/lib/forms.js`,
and the MCP's `catalog.json` + hand-written `ACTION_HINTS`/`EXTRA_FILTERS`. Every change needs a developer in all four.
The registry makes the backend the single source of truth, served to the web app and to agents.

## 2. Goals, non-goals, anti-goals

**Goals**
- The admin changes lists, permissions, modules, custom fields and automation rules from a Settings screen; the change
  reaches every user, every gunicorn worker and every MCP client within seconds, without a deploy.
- One description of the system (`/api/meta/`) feeds the web app and the MCP server; `choices.js`, the enum parts of
  `forms.js`, and the MCP's `catalog.json` stop being hand-maintained.
- Every configuration change is audited (who, when, before/after).
- Everything that works today keeps working with the default configuration: the seeded registry reproduces current
  behaviour exactly, proven by tests.

**Non-goals (this design)**
- A visual page/layout builder, custom reports builder, or custom entities (new record types).
- Multi-tenancy (several companies in one install).
- A remote MCP endpoint for claude.ai web/mobile. Personal access tokens (§6) make it possible later; not built here.

**Anti-goals (failure even if it "works")**
- An admin setting that lets a role read or change data the server would otherwise refuse, in a way that bypasses
  the constitution's locked rules (§10).
- Configuration that can corrupt money: no admin setting may change how amounts, balances, invoice/payment states or
  commissions are computed (constitution II).
- Renaming a list value silently breaking a side effect (e.g. renaming "Won" stops projects being created).
- Slower pages: configuration lookups must not add queries per row or measurable latency (constitution VIII).

## 3. Constraints

- Constitution v1.2.0, notably: I (server-enforced permissions, tests prove refusal), II (exact money), IV (audit),
  VI (tested backend), VII (single 12 GB server, no new heavy components), VIII (performance budgets, no N+1).
- **Constitution conflict, resolved by amendment**: constitution I says finance is CEO + Sales only; `core/roles.py`
  already gives HR finance (user decision 2026-11-12), and the user now wants finance grantable by the admin (§12 Q3).
  Principle I must be amended before Phase 3 ships (§14). Redefining a principle is a MAJOR bump: v1.2.0 → v2.0.0.
- Production runs gunicorn with 3 workers (`docker/entrypoint.sh`) and `LocMemCache` (`settings.py`): each worker has its
  own cache, so a plain cache invalidation in one worker does not reach the others.
- UI is FR / AR (RTL) / EN: every label the admin types needs three languages.
- Tests run on SQLite, production on PostgreSQL: JSON storage and lookups must work on both.
- Production is many commits behind `main` (deploy jobs skip: `VPS_SSH_KEY`/`VERCEL_TOKEN` not set). Owner action,
  outside this design, but nothing here reaches users until it is fixed.

## 4. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | **Settings registry in Django**: config tables + one `/api/meta/` endpoint read by the web app and the MCP; automations on the existing audit write path | We build the admin screens; one model for all four kinds of change, server checks stay authoritative, nothing new to host | **[USER] chosen** |
| B | Bolt-on libraries: `django-rules`, `django-constance`, `django-eav2`, self-hosted n8n | Faster start; four separate config models and admin UIs, no single description for the MCP, n8n costs RAM on a server already running whisper + llama | Rejected |
| C | Move to Odoo | Everything configurable out of the box; throws away the rebuild, the role model and the DZD finance rules | Rejected |
| D | Rewrite in Rust (user question) | Speed is not the bottleneck (DB + network; AI already in C++); ~7,900 lines + 185 tests to redo; runtime configurability is harder in a static language; constitution says "stack is kept" | Rejected |

## 5. Architecture overview

```
                       ┌──────────────────── backend (Django) ─────────────────────┐
 Admin (Settings UI) ─▶│ config app: ChoiceOption · Capability grid · ModuleSwitch │
                       │             CustomFieldDef · AutomationRule · ConfigVersion │
                       │      │ writes bump ConfigVersion (same transaction) + audit │
                       │      ▼                                                      │
                       │ registry (per-worker memory, keyed by ConfigVersion)        │
                       │   ├─▶ permission classes / scoping (level per capability)   │
                       │   ├─▶ serializers (choice + custom-field validation)        │
                       │   ├─▶ AuditMixin / audited_update ─▶ events ─▶ automations  │
                       │   └─▶ GET /api/meta/  (role-filtered, ETag = version+role)  │
                       │ every response: header  X-Config-Version: <n>               │
                       └──────────────▲───────────────────────────▲──────────────────┘
                                      │                           │
                 web app: useMeta() ──┘          MCP server ──────┘ (PAT auth; refetches
                 (choices, forms, menus,          meta when X-Config-Version changes;
                  permission flags)               no more catalog.json)
```

New Django app: **`config`** (registry models, `/api/meta/`, admin endpoints, automation engine). Existing apps read
from it through a small API (`config.registry`), never by querying config tables directly.

## 6. Phase 0 — Land the MCP server and add personal access tokens

**0a. Merge PR #2** **[CLAUDE]**
- Rebuild `mcp/src/bizloop_mcp/catalog.json` on top of current `main` (it lacks `email/addresses`, `email/threads`,
  `email/templates` from PR #3; the PR's own CI freshness check would fail after merge). Then merge.
- No other change to the PR: it is the interim integration until Phase 1 replaces the catalog.

**0b. Personal access tokens (PATs)** **[CLAUDE]**
- Model `PersonalAccessToken`: user, name, `prefix` (first 8 chars, shown in UI), `token_hash` (SHA-256; the token is
  shown once at creation), `scope` (`read` | `write`), `expires_at` (default 90 days, nullable = never),
  `last_used_at`, `revoked_at`, `created_at`.
- Token format `bzl_<random 32 bytes urlsafe>`. DRF authentication class accepts `Authorization: Bearer bzl_…`
  alongside JWT. A `read` token is refused on any unsafe method (405/403 before the view).
- The token acts as its user: role, branch and scoping unchanged. Creating/revoking a token is audited. A user manages
  only their own tokens; the CEO can revoke anyone's.
- Profile page: "Access tokens" section (create, copy once, revoke, last used).
- MCP: `BIZLOOP_TOKEN` replaces username/password (password login kept as fallback for one release);
  `bizloop-mcp-setup` asks for a token instead of a password and stores it in the same private file.
- `last_used_at` written at most once per minute per token (no write per request).
- Throttle: same `UserRateThrottle` as JWT users.

## 7. Phase 1 — Registry foundation and `/api/meta/` (full design)

### 7.1 Versioning and caching
- `ConfigVersion`: single row, integer `version`. **Every** config write (any model in `config`) increments it in the
  same database transaction, through one helper (`bump()`), never by hand.
- `config.registry.get()` returns an immutable snapshot of the whole configuration, cached in worker memory keyed by
  version. A worker re-reads the version from the DB at most once per second (monotonic clock); if it changed, it
  rebuilds the snapshot (a handful of queries, all config tables are small). The worker that made the write rebuilds
  immediately. Worst-case staleness in other workers: ~1 s. **[CLAUDE]**
- Tests: a setting `CONFIG_VERSION_CHECK_INTERVAL = 0` so every request re-checks (deterministic).
- Middleware adds `X-Config-Version: <n>` to every API response (exposed via CORS) so clients know when to refetch.

### 7.2 `GET /api/meta/`
- Authenticated (JWT or PAT). Role-filtered: a user only sees choice sets, modules, custom fields and resources their
  role may use.
- Response (frontend part, target < 20 KB gzipped):
  ```json
  {
    "version": 42,
    "user": {"id": 7, "role": "SALES", "branch": null},
    "permissions": {"finance": true, "sales": true, "sales_write": true, "...": "same flags as /auth/me/ today"},
    "modules": {"sales": true, "delivery": true, "finance": true, "voice": false, "email": true},
    "choices": {
      "deal.stage": [{"code": "NEW", "label": {"en": "New inquiry", "fr": "…", "ar": "…"}, "meaning": "OPEN",
                      "order": 10, "color": "ink", "active": true, "system": true}, "..."],
      "lead.source": ["..."]
    },
    "custom_fields": {"lead": [], "deal": []},
    "lookups": {"contact-statuses": "/api/contact-statuses/", "...": "existing FK lookup tables, unchanged"}
  }
  ```
- `GET /api/meta/?include=resources` adds the API description the MCP needs (resources, operations, writable fields
  with types/enums/required, filters, search/ordering fields, actions with methods and descriptions). Built once per
  worker from drf-spectacular's `SchemaGenerator` (as `mcp/scripts/build_catalog.py` does today, moved into the
  backend), then merged per config version with choices and custom fields. Role-filtered: resources the role cannot
  reach are left out.
- `ETag` = `"<version>-<user id>"` (meta holds all three label languages, so it does not vary by UI language);
  `If-None-Match` → 304.
- `/api/auth/me/` keeps its `permissions` object (computed from the registry) so `Gate perm=…` keeps working during
  the migration.

### 7.3 Moving knowledge next to the code
- PR #2's `ACTION_HINTS` become `@extend_schema(description=…)` on each action in the viewsets; `EXTRA_FILTERS`
  become `OpenApiParameter`s on the views that read them by hand (`tasks`: `mine`, `overdue`; `invoices`: `overdue`).
  The schema and the MCP then describe the same thing, and a developer adding an action documents it in one place.

### 7.4 Frontend
- `useMeta()` (TanStack Query, key `['/meta/']`, `staleTime: Infinity`). The `api.js` response interceptor compares
  `X-Config-Version` with the cached meta version and invalidates `['/meta/']` when it differs.
- `useChoices('deal.stage')` returns `[{value, label}]` with the label in the current UI language (fallback EN).
  `choices.js` is replaced step by step (one choice set per PR is fine); badge colours come from `color`.
- `forms.js` keeps its per-form field configs; enum options and custom fields come from meta (§9).

### 7.5 MCP server changes
- On start (and whenever a response's `X-Config-Version` differs from the cached one) fetch
  `/api/meta/?include=resources` and use it in place of the bundled `catalog.json`. Keep `catalog.json` only as an
  offline fallback for one release, then delete it, `build_catalog.py`, and the CI freshness job.
- Tools are unchanged (`describe_resource` now shows admin-added stages and custom fields automatically).
- `whoami` also returns `modules`; tools for a disabled module answer "module turned off by the admin".

### 7.6 Admin API and UI
- `/api/config/...` endpoints for each config model; permission: the admin role(s) (§12 Q1). Every write audited
  through `AuditMixin` and bumps the version.
- Settings → "Configuration" with tabs: Lists, Roles & permissions, Modules, Custom fields, Automations
  (tabs appear as each phase ships).

## 8. Phase 2 — Editable lists (full design)

### 8.1 Model
`ChoiceOption`: `set_key` (e.g. `deal.stage`), `code` (immutable, `[A-Z0-9_]{1,30}`), `label_en`, `label_fr`,
`label_ar`, `meaning` (from the set's allowed meanings, or blank), `order`, `color`, `is_active`, `is_system`
(seeded and referenced by code: cannot be deleted or re-meaninged, only relabelled/reordered/recoloured).
Unique (`set_key`, `code`).

### 8.2 Storage stays a code in the existing CharField **[CLAUDE]**
- Records keep storing the code string in their current field (`Deal.stage = 'WON'`). No data migration; filters
  like `stage=WON` keep working for the web app, CSV and the MCP.
- The model fields drop `choices=` (schema-only migration, no DB change); serializers validate the value against the
  active options of the set from the registry. Field `max_length` must be ≥ 30 (builder checks each field).
- Archiving (`is_active=False`) instead of deleting: existing records keep the code and show the label with
  "(archived)"; the value can no longer be chosen. Hard delete only for a non-system option used by no record.

### 8.3 Classification of every list **[CLAUDE]**

| Class | Lists | Admin can |
|---|---|---|
| **Locked** (money state machines, scheduler logic, audit) | quote status, invoice status, credit-note/refund status, payment status, transaction kind, category kind, commission base, commission status, recurring frequency, audit action | nothing (shown read-only, labels via i18n as today) |
| **Mapped** (side effects depend on meaning) | deal stage, lead status, task status, project status, priority | relabel, reorder, recolour, archive non-system values, **add** values that carry one of the allowed meanings |
| **Free** (labels only, no logic) | lead source, industry, activity type, payment method, money-account kind | everything (add, relabel, reorder, archive) |
| **Phase 3** | role, branch | become their own registry tables (`RoleDef`, `BranchDef`, §9.1); until Phase 3 ships, relabel only |

Allowed meanings for mapped sets, and the code that switches from codes to meanings:

| Set | Meanings | Code that changes |
|---|---|---|
| `deal.stage` | `OPEN`, `WON`, `LOST` (`QUOTE_SENT` is a system option with meaning `OPEN`; the quote hook targets that code and uses `order` to decide which deals to advance) | `DealViewSet.after_save` (WON → project), LOST requires `lost_reason`, `QuoteViewSet.after_save` (advance deals whose stage `order` is below `QUOTE_SENT`'s instead of `stage__in=['NEW','CONTACTED','BRIEF']`), pipeline/kanban, dashboard, finance CAC "won" counts |
| `lead.status` | `OPEN`, `CONVERTED`, `DISQUALIFIED` | `convert` action, dashboards |
| `task.status` | `OPEN`, `ACTIVE`, `REVIEW`, `BLOCKED`, `DONE` | overdue logic, digests, blocker notifications, MCP `my_tasks` default (= not DONE meaning) |
| `project.status` | `PLANNED`, `ACTIVE`, `ON_HOLD`, `DONE`, `CANCELLED` | dashboards, economics |
| `task.priority` | ranks only (`order`) | sorting, digests |

The builder greps every literal use (`Stage.WON`, `'DONE'`, `status__in=[...]`, ~26 non-test sites) and replaces it
with `registry.codes(set_key, meaning=…)`. A test fails if a mapped set has no active option for a required meaning;
the admin API refuses to archive the last option of a required meaning.

### 8.4 Seed
A data migration seeds every set from today's TextChoices with identical codes, labels (EN source + existing FR/AR
dictionary entries) and order, all `is_system=True`. Golden test: meta's choice sets equal the old `choices.js`.

## 8b. Phase 2b — Mail configuration (full design)

**Today** (`backend/email_inbox`, PR #3): the CEO (and HR, via full access) creates `EmailAddress` rows in Mail
Settings. Each address grants access to **one role or one owner**, with no read/send distinction; any domain is
accepted although Resend can only send from verified domains; inbound mail to an unknown address is dropped
(`ResendWebhookView` answers "unknown recipient"); the signature is per user only; templates are plain text without
variables or visibility rules.

**Changes** **[CLAUDE]**
1. **Mail domains.** `MailDomain(domain, is_default, verified, checked_at)`, seeded with `bizloop.consulting`.
   Admin adds a domain; the backend checks its status with Resend (`GET /domains`) and shows the DNS records still
   missing. Addresses can only be created on a verified domain (serializer validation).
2. **Mailbox members.** `MailboxMember(address, user | role, access)` with access `read` | `send` | `manage`
   (manage = edit members/signature of that mailbox). Replaces the single `role`/`owner` fields; a data migration
   turns each existing `role` into a role member with `send` and each `owner` into a user member with `manage`.
   `scope_email_threads` and `visible_addresses` read members; sending (compose/reply/forward) requires `send` on the
   `from` address; CEO/HR keep full access (capability `mail_admin`, seeded for CEO + HR).
3. **Personal addresses.** Setting `personal_address_pattern` (e.g. `{first}.{last}`, `{username}`; blank = off).
   When the admin creates a user (Team page), the form proposes the address from the pattern and creates it with that
   user as `manage` member; the admin can edit or skip it. A "Create personal addresses" button backfills existing
   users (preview first, nothing created without confirmation).
4. **Aliases and catch-all.** `EmailAddress.aliases` (other addresses on a verified domain that deliver into the
   same mailbox, e.g. `contact@` → `sales@`). Setting `unknown_recipient`: `drop` (today) or `catch_all:<address id>`.
   Inbound routing: exact address → alias → catch-all → drop.
5. **Identity per mailbox.** `display_name` ("Bizloop Sales") and `signature` per address; sending from a shared
   mailbox uses the mailbox signature, from a personal one the user's own (today's behaviour).
6. **Templates with variables and visibility.** Variables `{{contact.first_name}}`, `{{account.name}}`,
   `{{deal.title}}`, `{{user.full_name}}`, `{{company.trade_name}}` (fixed list, rendered server-side with no code
   execution; unknown variables left visible so the sender notices); template `visible_to` = all or a set of
   roles/mailboxes; optional `category`. Composer fills variables from the thread's contact/account or chosen deal.
7. **Mail module switch.** `mail` is a module (§9.1): off = no inbox menu, mail endpoints 403, webhook still stores
   inbound mail so nothing is lost while it is off.
8. **Automations and MCP.** Phase 5's "send email" action uses a template and a mailbox the rule creator can `send`
   from. The MCP sees mailboxes and templates through `/api/meta/?include=resources` like any resource; sending
   mail through the MCP is a write (blocked in read-only mode; the MCP instructions ask the agent to confirm first).

**Permissions and audit**: address, domain, member, alias, template and setting changes are audited and bump the config
version. Every new endpoint gets refusal tests (contributor cannot manage mailboxes; a `read` member cannot send;
a non-member cannot see threads; unverified domain refused).

**Performance**: thread lists keep one query for scoping (members joined via `Exists` subquery, no N+1); inbound
routing loads active addresses + aliases once per webhook call (as today).

## 9. Phases 3–5 — contracts (each gets its own design pass and Spec Kit spec before building)

### 9.1 Phase 3 — Roles, branches, modules and permissions
- **[USER] Roles are data.** `RoleDef(code, label_en/fr/ar, description, is_system, is_active, order)`, seeded with
  the eight current roles (`is_system=True`: cannot be deleted; CEO cannot be renamed away from full access).
  `Profile.role` keeps storing the code (CharField, `choices=` dropped, validated against the registry). A new role
  starts with every capability at `none`; the admin can also create one by copying an existing role's grid.
  A role in use cannot be deleted, only archived after its users are moved.
- **[USER] Branches are data.** `BranchDef(code, label_en/fr/ar, head_role → RoleDef nullable, is_active, order)`,
  seeded with ENGINEERING, MEDIA, AI, GENERAL and today's heads (CTO, CMO, HEAD_AI). `HEAD_BRANCH` and
  `head_branch_of()` read from it. Branch fields on leads/deals/projects/tasks/transactions keep storing the code.
  Finance "by branch" reports group by code and take labels from the registry; archived branches still appear in
  historical reports.
- **Role checks become capability checks.** Every literal role test in code (`r in {Role.CEO, Role.COO, Role.HR}` in
  `scope_projects`/`scope_tasks`, `FULL_ACCESS_ROLES`, `GLOBAL_SALES`, `HEAD_BRANCH`, `has_role(...)`) is replaced by
  the capability level of the user's role, so a new role behaves exactly as the grid says. Grep target: `core/roles.py`,
  `core/scoping.py`, `core/permissions.py`, `core/serializers.py` (`get_permissions`), digests, dashboard.
- **Capabilities** = today's flags (`finance`, `sales`, `sales_write`, `crm_write`, `billing`, `delivery_all`,
  `delivery_manage`, `people_manage`, `audit`, `approve_payouts`) plus one per module (`voice`, `email`, …).
- **Grid** `RoleCapability(role, capability, level)` with level `none | own | branch | all` (levels that make no
  sense for a capability are not offered). Permission classes and `scoping.py` read the level from the registry;
  the relationship rules inside each scope function (assignee/reviewer/project owner…) stay in code.
- **ModuleSwitch(module, enabled)**: a disabled module's endpoints answer 403 "module disabled", menus hide it,
  the MCP drops its resources.
- Seeded from `core/roles.py` exactly. **Golden test**: for every role × endpoint × method in the router, the
  allow/deny result with the seeded grid equals today's result.
- Locked cells (§10) are not editable through the API (tested).
- **[USER] Finance is grantable.** The admin may grant `finance`, `billing` and `approve_payouts` to any role. Because
  this exposes capital, payouts and commissions, granting a finance capability requires a confirmation step in the UI
  (the API needs `confirm: true`), writes an audit row, and notifies every CEO/HR user. Default grid: CEO, HR, Sales
  (today's behaviour).
- **Admin capability.** A capability `configure` (who may use `/api/config/*`), seeded for CEO and HR (§12 Q1).
  The CEO's `configure` cannot be removed, so the system can never lock everyone out.

### 9.2 Phase 4 — Custom fields
- `CustomFieldDef(entity, key, label_en/fr/ar, type, required, options, order, visible_capability, is_active)`.
  Types: text, long text, number, decimal (string, like money), date, boolean, select, multiselect, user.
- Entities (first cut): account, contact, lead, deal, project, task. **Not** quotes, invoices, payments or finance.
- Values in a `custom = JSONField(default=dict)` column on each entity (works on SQLite and PostgreSQL; GIN index on
  PostgreSQL). A serializer mixin validates by definition; unknown keys refused; `required` enforced on create only
  (existing records are not invalidated).
- Shown in forms, detail pages, list columns (opt-in), CSV export/import, search (text types), MCP
  `describe_resource`. Filters `cf_<key>=…` on list endpoints. Audit diffs include `custom` automatically.
- Deactivating a field hides it; values stay in the JSON.

### 9.3 Phase 5 — Automations
- `AutomationRule(name, active, entity, trigger, conditions, actions, created_by)` + `AutomationRun` log.
- **Triggers**: created, updated, field changed (field, optional from/to), date-relative (N days before/after a date
  field, evaluated by `run_scheduler`).
- **Conditions**: field `op` value, ops `= ≠ in > < is empty`, on standard and custom fields, joined by AND.
- **Actions** (fixed list): notify (user / role / record owner) via `notify()`, create task (title template,
  assignee, due offset), set a field (only mapped/free list fields and custom fields; never money, ownership is
  allowed with audit), add an activity note, send an email from a Bizloop Mail template.
- **Event source**: `AuditMixin` and `audited_update` emit an event after commit (`transaction.on_commit`) for every
  audited create/update; instant rules run there, delayed ones in `run_scheduler`.
- **Loop guard**: writes made by an automation carry a context flag; they are audited (actor = the rule's creator,
  marked "via automation <name>") but do not trigger rules again. Max 20 actions per event.
- Automations never move money, issue/void documents or change permissions.
- Existing hard-coded side effects (WON → project, blocker alerts, quote → deal stage) stay in code and are listed
  read-only in the Automations tab as "built-in".

## 10. Locked invariants (no configuration can change these)

1. The CEO has every capability at level `all`, including `configure`; the CEO role cannot be edited, archived or
   deleted.
2. Finance capabilities may be granted to any role (amended Principle I), but only by an admin, with explicit
   confirmation, an audit row and a notification to every CEO/HR user.
3. Money rules: locked lists (§8.3), decimal storage, void-not-delete, payment/commission transactions.
4. Every config change and every automation write is audited.
5. One accountable owner per lead/deal/project/task (custom fields and automations cannot null an owner).
6. The server is the control: the frontend hides what meta says is off, but every check runs in the API.

## 11. Testing and performance

**Tests (constitution VI)**
- Golden tests: seeded choices = today's enums; seeded grid = today's permission results for every role × route × method.
- Refusal tests for every new endpoint (`/api/meta/`, `/api/config/*`, PATs) per role.
- Locked-cell tests, last-meaning tests, archive behaviour, custom-field validation, automation loop guard.
- Version propagation test (two registry instances, write in one, the other sees it after the interval).
- PAT: read scope refused on writes, revoked/expired refused, token never stored in clear, audit rows written.
- MCP: unit tests against a fake `/api/meta/`; e2e test that an admin-added deal stage appears in `describe_resource`.

**Performance budget (constitution VIII)**
- Registry: 0 extra queries per request when warm; ≤ 1 version query per worker per second.
- `/api/meta/` p95 < 50 ms warm, < 20 KB gzipped without resources; with resources < 300 ms cold build, cached after.
- Custom fields add 0 queries to list endpoints (`QueryCountTests` extended to cover them).
- Measured with the existing query-count tests plus a timing test on seeded data (10k contacts, 50k activities).

## 12. Decisions (2026-12-16)

1. **[USER] Admin = CEO + HR** (capability `configure`, §9.1).
2. **[USER] The admin may create new roles** (`RoleDef`, §9.1).
3. **[USER] Finance is admin-configurable** (constitution amendment, §9.1, §10, §14).
4. **[USER] The admin may add branches** (`BranchDef`, §9.1).

## 13. Left to the builder

- Exact table/field names, URL names, the admin UI layout within the Settings page, colour palette for options.
- Order of migrating `choices.js` sets (any order; one set per PR is fine).
- Whether `X-Config-Version` invalidation lives in `api.js` or `hooks.js`.
- PAT token length/encoding details within the format above.

## 14. Delivery order and process

Phase 0 (merge PR #2 + PATs) → 1 (registry + meta + MCP live) → 2 (lists) → 2b (mail configuration) →
3 (roles, branches, modules, permissions) → 4 (custom fields) → 5 (automations).
Phase 2b uses today's role codes for mailbox members; Phase 3 later validates them against `RoleDef`.

**Constitution amendment (before Phase 3 ships), v1.2.0 → v2.0.0, needs the user's approval of the wording:**
Principle I, first two bullets become: "The CEO role MUST have access to every record and action, and this cannot be
configured away. Roles, branches and their permissions are configured by the admin (CEO and HR); finance data
(money accounts, capital, income, expenses, commissions, payouts, financial reports) MUST be readable and writable only
by roles the admin has explicitly granted finance access, by default CEO, HR and Sales. Every grant is audited and
announced to the admins." The third bullet (every endpoint declares its rule and a test proves refusal) stays, with
tests run against the seeded default grid. `CLAUDE.md` ("Finance … is CEO + SALES only") is updated to match. Each phase: Spec Kit spec (what/why, from this design) → plan with Constitution
Check and performance budget → tasks → implement, on its own branch and PR. Phases 3–5 get a short design pass first.
