# Admin configuration — Phase 0 + 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Land Houdaifa's MCP server, give users personal access tokens, and build the configuration registry with
`/api/meta/` so the web app and the MCP read one live description of the CRM.

**Architecture:** A new Django app `config` holds `ConfigVersion` and `config.registry` (a per-worker snapshot keyed by
version, re-checked at most once a second). `/api/meta/` serves the snapshot filtered by the user's role; every API
response carries `X-Config-Version`. The MCP fetches `/api/meta/?include=resources` instead of its bundled catalog.
Personal access tokens (`bzl_…`) authenticate the MCP without storing passwords.

**Tech Stack:** Django 5.2, DRF, drf-spectacular, simplejwt; React 18 + TanStack Query; Python `mcp` 2.3 + httpx.

**Spec:** `specs/003-admin-configuration/design.md` (§6 Phase 0, §7 Phase 1)

## Global Constraints

- Every new endpoint has a refusal test per unauthorized role (constitution I, VI).
- PAT creation and revocation are audited (`core.audit.record`) (constitution IV).
- Registry: 0 extra queries per request when warm; ≤ 1 version query per worker per second (`CONFIG_VERSION_CHECK_INTERVAL = 1.0`, tests set `0`).
- `/api/meta/` without resources: p95 < 50 ms warm, < 20 KB gzipped.
- PAT format `bzl_` + `secrets.token_urlsafe(32)`; stored as SHA-256 hex; `prefix` = first 12 chars of the token; default expiry 90 days; scopes `read` | `write`; `last_used_at` written at most once per 60 s.
- Backend test command: `cd backend && .venv/bin/python manage.py test tests --parallel 1`. Frontend: `cd frontend && npm run lint && npm run build` (no test runner). MCP: `cd mcp && pip install -e ".[test]" && pytest -q tests`.
- UI strings through `t()` with FR/AR entries; logical CSS classes (`ms-`, `ps-`, `start-`).
- Work on branch `feat/admin-configuration`; one commit per task.

## Review Focus

1. A PAT whose user has `must_change_password` set is refused like a JWT (only the password endpoints answer) → test in Task 2.
2. A revoked, expired or malformed token, or a token of a deactivated user, answers 401 (never 500) → tests in Task 2.
3. A CONTRIBUTOR's `/api/meta/` and `?include=resources` contain no finance resources or finance choice sets → tests in Tasks 6 and 7.
4. The MCP pointed at the old production (no `/api/meta/`, 404) keeps working from the bundled catalog and says so in `whoami` → test in Task 8.
5. A fresh database (no `ConfigVersion` row yet, e.g. right after migrate) serves version 1 instead of crashing → test in Task 5.

## Constitution Check

| Principle | How this plan complies |
|---|---|
| I Server-enforced permissions | PATs act as their user; role filtering of meta is a convenience, every endpoint keeps its checks; refusal tests per endpoint |
| II Exact money | No money logic touched |
| III Ownership | Not touched |
| IV Traceable changes | PAT create/revoke audited; config version bumps only through `bump()` (audited config writes start in Phase 2) |
| V Human-confirmed AI | MCP instructions unchanged: agents confirm before writes |
| VI Tested backend | Each task is test-first; QueryCountTests extended in Task 5 |
| VII Lean self-hosting | No new service; LocMem + DB version counter instead of Redis |
| VIII Performance | Budgets above; measured by `tests/test_config_meta.py::MetaPerformanceTests` and query-count assertions |

---

### Task 1: Land PR #2 on `main` first (owner action, ask before doing it)

PR #2 is merged on its own so the team install is not blocked by this branch's review.

- [ ] **Step 1 (needs the owner's OK: pushes to Houdaifa's PR branch `feat/mcp-server`)**: on `feat/mcp-server`, merge `main`, run `mcp/scripts/build-catalog.sh`; expected diff adds `email/addresses`, `email/threads`, `email/templates`. Commit "MCP: rebuild catalog with the Bizloop Mail endpoints" and push.
- [ ] **Step 2**: CI on PR #2 green (`MCP server tests and catalog`, backend, frontend).
- [ ] **Step 3 (owner's OK: merges PR #2 into `main`)**: merge PR #2.
- [ ] **Step 4**: `git switch feat/admin-configuration && git rebase main` → the branch now contains `mcp/`; MCP tests `18 passed`.

Tasks 2–7 and 9 do not depend on `mcp/`; only Task 8 does. If PR #2 is still open when Task 8 starts, stop and ask.

---

### Task 2: Personal access token model and authentication

**Files:**
- Modify: `backend/core/models.py` (add `PersonalAccessToken`)
- Create: `backend/core/migrations/00NN_personalaccesstoken.py` (via makemigrations)
- Modify: `backend/core/authentication.py` (add `PersonalAccessTokenAuthentication`)
- Modify: `backend/simplecrm/settings.py` (`DEFAULT_AUTHENTICATION_CLASSES`: PAT class **before** `SessionAwareJWTAuthentication`)
- Test: `backend/tests/test_tokens.py`

**Interfaces:**
- Produces:
  - `PersonalAccessToken` fields: `user` (FK, related_name `access_tokens`), `name` CharField(80), `prefix` CharField(12, db_index), `token_hash` CharField(64, unique), `scope` CharField(5, choices `read`/`write`), `expires_at` DateTimeField(null), `last_used_at` DateTimeField(null), `revoked_at` DateTimeField(null), `created_at` auto.
  - `PersonalAccessToken.issue(user, name: str, scope: str, days: int | None = 90) -> tuple[PersonalAccessToken, str]` (returns the row and the clear token, shown once).
  - `PersonalAccessToken.hash(token: str) -> str` (staticmethod, SHA-256 hex).
  - `PersonalAccessTokenAuthentication.authenticate(request) -> (user, token_row) | None`: returns `None` for any `Bearer` value not starting with `bzl_` (so JWT still works).

- [ ] **Step 1: Write the failing tests** in `tests/test_tokens.py` (class `TokenAuthTests(BizloopTestCase)`, using the real client with `HTTP_AUTHORIZATION`, not `force_authenticate`):
  - `test_valid_write_token_authenticates`: `issue(sales, 'mcp', 'write')` → `GET /api/auth/me/` 200 with `username == 'sales'`.
  - `test_read_token_refused_on_write`: read token → `POST /api/accounts/ {"name": "X"}` → 403; `GET /api/accounts/` → 200.
  - `test_revoked_token_401`, `test_expired_token_401` (`expires_at` in the past), `test_unknown_token_401` (`bzl_nope`), `test_inactive_user_token_401`.
  - `test_must_change_password_applies`: profile `must_change_password=True` → `GET /api/accounts/` 403; `GET /api/auth/me/` 200.
  - `test_token_stored_hashed`: `token_hash != token` and `token not in str(model_to_dict(row))`.
  - `test_last_used_written_once_per_minute`: two requests within 60 s → `last_used_at` unchanged after the second (freeze with `unittest.mock.patch('django.utils.timezone.now')`).
  - `test_jwt_still_works`: login via `/api/auth/login/` and use the access token → 200.
  - `test_expired_or_garbage_jwt_is_401_not_403`: `HTTP_AUTHORIZATION='Bearer garbage'` on `/api/accounts/` → 401 and a `WWW-Authenticate` header (the web app and the MCP refresh only on 401).
  - `test_sign_out_everywhere_revokes_tokens` and `test_password_change_revokes_tokens`: after `POST /api/auth/logout/ {"everywhere": true}` (or the endpoint/flag the existing "sign out everywhere" uses; check `LogoutView`) and after `POST /api/auth/change-password/`, the token answers 401.

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python manage.py test tests.test_tokens --parallel 1` → errors (`PersonalAccessToken` not defined).

- [ ] **Step 3: Implement the model, migration and authentication class**

Implement `authenticate_header(self, request) -> 'Bearer realm="api"'` (DRF takes the header from the **first** authentication class; without it every 401 becomes 403). Lookup by `token_hash` with `select_related('user__profile')`; refuse revoked/expired/inactive with `AuthenticationFailed`; refuse unsafe methods for `read` scope with `PermissionDenied('This token is read-only.')`; reuse `ALLOWED_WHILE_MUST_CHANGE` from the same module; update `last_used_at` with a queryset `.update()` only when null or older than 60 s. **[CLAUDE] Tokens end with sessions**: the code paths that bump `Profile.session_version` (password change, "sign out everywhere", deactivation; see `core.authentication.end_sessions`) also set `revoked_at` on the user's live tokens, matching audit B1-04/B2-04.

- [ ] **Step 4: Run tests** → `tests.test_tokens` pass; full suite pass.

- [ ] **Step 5: Commit** — `git commit -m "Personal access tokens: model and Bearer bzl_ authentication"`

---

### Task 3: Token management API

**Files:**
- Modify: `backend/core/serializers.py` (`AccessTokenSerializer`)
- Modify: `backend/core/views.py` (`AccessTokenViewSet`)
- Modify: `backend/simplecrm/urls.py` (`router.register('auth/tokens', core_views.AccessTokenViewSet, basename='access-tokens')`)
- Test: `backend/tests/test_tokens.py` (class `TokenApiTests`)

**Interfaces:**
- Consumes: `PersonalAccessToken.issue(...)` (Task 2).
- Produces: `GET /api/auth/tokens/` (own tokens; CEO/HR: all, with `?user=<id>`), `POST /api/auth/tokens/ {name, scope, days?}` → 201 with `token` (clear, only in this response), `POST /api/auth/tokens/<id>/revoke/` → 200. No PATCH/PUT/DELETE (405). Serializer fields: `id, name, prefix, scope, expires_at, last_used_at, revoked_at, created_at, user` (+ `token` on create).

- [ ] **Step 1: Write failing tests**
  - `test_create_returns_token_once`: POST → 201, `token.startswith('bzl_')`; following GET items have no `token` key.
  - `test_list_only_own_tokens`: contributor sees only their own; CEO sees all.
  - `test_revoke_own`, `test_cannot_revoke_others_token` (contributor → 404), `test_ceo_can_revoke_any`.
  - `test_token_cannot_create_tokens`: request authenticated by a PAT to `POST /api/auth/tokens/` → 403 (a leaked token cannot mint more).
  - `test_create_and_revoke_audited`: `AuditLog` rows with `model='core.personalaccesstoken'`, actions CREATE and UPDATE, no `token_hash` in `changes`.
  - `test_unauthenticated_refused`: anonymous → 401.
- [ ] **Step 2: Run to verify failure** → 404 on the route.
- [ ] **Step 3: Implement** `AccessTokenViewSet(AuditMixin, mixins.ListModelMixin, mixins.CreateModelMixin, GenericViewSet)` plus `revoke` action; add `token_hash` to `core.audit.SECRET_FIELDS`; queryset scoped with `is_ceo(user)`; refuse token-authenticated create via `isinstance(request.auth, PersonalAccessToken)`.
- [ ] **Step 4: Run tests** → pass; full suite pass.
- [ ] **Step 5: Commit** — `git commit -m "Access token API: create, list, revoke (audited)"`

---

### Task 4: Access tokens on the Profile page

**Files:**
- Create: `frontend/src/components/AccessTokens.jsx`
- Modify: `frontend/src/pages/admin/Profile.jsx` (render `<AccessTokens />` as a section)
- Modify: `frontend/src/lib/i18n.jsx` (FR/AR strings)

**Interfaces:**
- Consumes: Task 3 endpoints via `useList('/auth/tokens/')` and `useSave(fn, ['/auth/tokens/'])`.

- [ ] **Step 1: Build the section**: table (name, prefix…, scope, expires, last used, status, Revoke button with confirm); "New token" form (name, scope select Read/Write, expiry select 30/90/365 days/never); after creation, a one-time panel showing the token with a Copy button and the text "Copy it now: it will not be shown again." Strings: "Access tokens", "For the AI assistant (MCP) and scripts. A token acts as you.", "New token", "Read only", "Read and write", "Revoke", "Never".
- [ ] **Step 2: Verify**: `cd frontend && npm run lint && npm run build` → clean. Manual: `npm run dev` + backend, create a token, copy it, `curl -H "Authorization: Bearer <token>" localhost:8000/api/auth/me/` → 200, revoke → 401.
- [ ] **Step 3: Commit** — `git commit -m "Profile: manage personal access tokens"`

---

### Task 5: `config` app — ConfigVersion, bump() and the registry

**Files:**
- Create: `backend/config/__init__.py`, `apps.py`, `models.py`, `registry.py`, `choice_sets.py`, `migrations/0001_initial.py` (model + data migration creating the row `pk=1, version=1`)
- Modify: `backend/simplecrm/settings.py` (`INSTALLED_APPS += ['config']`; `CONFIG_VERSION_CHECK_INTERVAL = float(os.environ.get('CONFIG_VERSION_CHECK_INTERVAL', '1'))`, and when running tests (`'test' in sys.argv`, as the test secret key already does) `CONFIG_VERSION_CHECK_INTERVAL = 3600` so the middleware adds 0 queries in every test)
- Modify: `backend/tests/base.py` (`BizloopTestCase.setUp` calls `config.registry.reset()`)
- Test: `backend/tests/test_config_registry.py`

**Interfaces:**
- Produces:
  - `ConfigVersion(models.Model)`: `version` PositiveBigIntegerField(default=1). Single row `pk=1`.
  - `config.registry.bump() -> int`: `UPDATE … SET version = version + 1` with `F()`, inside the caller's transaction; returns the new version; updates this worker's cached version/snapshot only in `transaction.on_commit` (a rolled-back config write must not leave the worker on a version the DB never committed).
  - `config.registry.reset() -> None`: clears this worker's cached state (tests).
  - `config.registry.current_version() -> int`: worker-cached, re-read from DB when `time.monotonic()` passed `CONFIG_VERSION_CHECK_INTERVAL`; creates the row (version 1) if missing.
  - `config.registry.get() -> Snapshot` where `Snapshot` is a frozen dataclass: `version: int`, `choices: dict[str, list[dict]]` (each option `{'code', 'label': {'en', 'fr', 'ar'}, 'meaning', 'order', 'color', 'active', 'system'}`).
  - `config.choice_sets.CHOICE_SETS: dict[str, tuple[type[TextChoices], str | None]]` — set key → (TextChoices class, capability flag required or `None`). Phase 1 keys: `deal.stage`, `lead.status`, `lead.source`, `task.status`, `task.priority`, `project.status`, `activity.type`, `role`, `branch` (capability `None`); `quote.status`, `invoice.status`, `payment.method` (`'sales'`); `transaction.kind`, `category.kind`, `money_account.kind`, `recurring.frequency`, `commission.base`, `commission.status` (`'finance'`). Labels: `en` = TextChoices label; `fr`/`ar` = `None` in Phase 1 (frontend falls back to `t(en)`); `meaning`/`color` = `None`; `order` = index × 10; `active`/`system` = `True`.

- [ ] **Step 1: Write failing tests** (`ConfigRegistryTests(BizloopTestCase)`, `@override_settings(CONFIG_VERSION_CHECK_INTERVAL=0)`):
  - `test_bump_increments`: `v = current_version(); bump(); assert current_version() == v + 1`.
  - `test_missing_row_serves_version_1`: delete all `ConfigVersion` rows → `current_version() == 1` and the row exists again.
  - `test_other_worker_sees_bump`: simulate a second worker by snapshotting `registry._state` copy, bump via `ConfigVersion.objects.update(version=F('version') + 1)`, then `get().version` reflects it.
  - `test_interval_caches_version`: with `CONFIG_VERSION_CHECK_INTERVAL=60`, after one `current_version()` call, `assertNumQueries(0)` for a second call.
  - `test_rolled_back_bump_not_cached`: inside `transaction.atomic()` call `bump()` then raise; afterwards `current_version()` equals the version before.
  - `test_choice_sets_match_textchoices`: for each key in `CHOICE_SETS`, codes in `get().choices[key]` equal `[c.value for c in cls]` in order.
- [ ] **Step 2: Run to verify failure** → `ModuleNotFoundError: config`.
- [ ] **Step 3: Implement** the app as specified (module-level `_state = {'version': None, 'checked_at': 0.0, 'snapshot': None}`; thread-safe enough for gunicorn sync workers; guard with `threading.Lock` anyway).
- [ ] **Step 4: Run tests** → pass; full suite (incl. `QueryCountTests`) unchanged.
- [ ] **Step 5: Commit** — `git commit -m "config app: ConfigVersion, bump() and per-worker registry snapshot"`

---

### Task 6: `X-Config-Version` header and `GET /api/meta/`

**Files:**
- Create: `backend/config/middleware.py` (`ConfigVersionMiddleware`), `backend/config/views.py` (`MetaView`), `backend/config/meta.py`
- Modify: `backend/simplecrm/settings.py` (append middleware after `CorsMiddleware`; `CORS_EXPOSE_HEADERS = ['X-Config-Version', 'ETag']`)
- Modify: `backend/simplecrm/urls.py` (`path('meta/', MetaView.as_view(), name='meta')`)
- Modify: `backend/core/serializers.py` (`MeSerializer.get_permissions` delegates to `config.meta.permission_flags(user)`)
- Test: `backend/tests/test_config_meta.py`

**Interfaces:**
- Consumes: `registry.get()`, `registry.current_version()`, `CHOICE_SETS` (Task 5).
- Produces:
  - `config.meta.permission_flags(user) -> dict` — moved verbatim from `MeSerializer.get_permissions` (same keys and values).
  - `config.meta.build_meta(user) -> dict` with keys `version`, `user` (`id`, `role`, `branch`), `permissions`, `modules` (Phase 1: `{'sales': True, 'delivery': True, 'finance': flags['finance'], 'voice': True, 'email': True}`), `choices` (only sets whose capability is `None` or true in `permissions`), `custom_fields` (`{}`), `lookups` (`{'contact-statuses': '/api/contact-statuses/', 'contact-sources': '/api/contact-sources/', 'activity-statuses': '/api/activity-statuses/'}`).
  - `MetaView` (IsAuthenticated): JSON of `build_meta`; `ETag: "<version>-<user id>-<role>-<branch>"` (role/branch edits do not bump the config version); `If-None-Match` equal → 304 empty.
  - Middleware sets `X-Config-Version` on every response whose path starts with `/api/` (uses `current_version()`, no extra query inside the interval).

- [ ] **Step 1: Write failing tests** (`MetaTests(BizloopTestCase)`):
  - `test_meta_requires_auth` → 401 anonymous.
  - `test_meta_shape_for_sales`: keys exactly as above; `choices['deal.stage'][5]['code'] == 'WON'`; `'transaction.kind' in choices`.
  - `test_contributor_gets_no_finance_or_sales_sets`: `'transaction.kind'`, `'invoice.status'` absent; `permissions['finance'] is False`.
  - `test_me_permissions_unchanged`: for every role, `/api/auth/me/` `permissions` equals a literal expected dict captured from the current implementation **before** the move (write this test first, against today's code, and keep it).
  - `test_etag_304`: second GET with `HTTP_IF_NONE_MATCH` = first `ETag` → 304; after `bump()` → 200.
  - `test_etag_changes_with_role`: change the user's `Profile.role` → same `If-None-Match` → 200 with the new role's choice sets.
  - `test_header_on_api_responses`: `GET /api/accounts/` has `X-Config-Version` equal to `current_version()`.
  - `MetaPerformanceTests.test_meta_queries_and_size`: warm `GET /api/meta/` as CEO runs ≤ 3 queries (auth + profile) and `len(gzip.compress(r.content)) < 20_000`.
- [ ] **Step 2: Run to verify failure** → 404 on `/api/meta/`.
- [ ] **Step 3: Implement** as specified.
- [ ] **Step 4: Run tests** → pass; full suite pass.
- [ ] **Step 5: Commit** — `git commit -m "GET /api/meta/ and X-Config-Version header"`

---

### Task 7: API description in the backend (`?include=resources`)

**Files:**
- Create: `backend/config/resources.py` (logic of `mcp/scripts/build_catalog.py`, as functions)
- Modify: viewsets with custom actions in `backend/sales/views.py`, `backend/delivery/views.py`, `backend/finance/views.py`, `backend/notifications/views.py`, `backend/core/views.py` — add `@extend_schema(description=…)` carrying each text from `ACTION_HINTS` in `mcp/scripts/build_catalog.py`; add `@extend_schema(parameters=[OpenApiParameter('mine', int, description='1 = only tasks assigned to me'), OpenApiParameter('overdue', int, …)])` on `TaskViewSet.list` and `('overdue', …)` on `InvoiceViewSet.list`
- Modify: `backend/config/views.py` (`include=resources`)
- Delete (end of task): `ACTION_HINTS`, `EXTRA_FILTERS` from `mcp/scripts/build_catalog.py`; the script calls `config.resources.build_resources()` instead
- Test: `backend/tests/test_config_meta.py` (class `ResourcesTests`)

**Interfaces:**
- Produces:
  - `config.resources.build_resources() -> dict[str, dict]` — same per-resource shape as `catalog.json` today (`description, operations, fields, filters, extra_filters, search, ordering, actions`); actions' `description` from the schema operation description; `extra_filters` from `OpenApiParameter`s not covered by `filterset_fields`. Cached once per process (`functools.cache`).
  - `config.resources.for_user(user, snapshot) -> dict` — drops resources whose list/retrieve GET is refused for this user (instantiate the viewset, set `request` with the user and method, call `get_permissions()` and `has_permission`), drops operations whose method is refused, replaces enum lists of fields mapped in `CHOICE_SETS` with the snapshot's active codes.
  - `GET /api/meta/?include=resources` adds `resources` to the payload (ETag suffix `-r`).

- [ ] **Step 1: Write failing tests**:
  - `test_resources_match_bundled_catalog`: `build_resources()` equals `json.load(mcp/src/bizloop_mcp/catalog.json)['resources']` (regenerated in Task 1) — proves the move lost nothing.
  - `test_contributor_resources_exclude_finance`: no key starting with `finance/`, no `invoices`, `payments`.
  - `test_sales_sees_finance_transactions_with_void_action`: `resources['finance/transactions']['actions']['void']['description']` starts with `Body: {reason}`.
  - `test_resources_cold_build_under_300ms`: clear the cache, time `build_resources()` < 0.3 s (skip on CI if `os.environ.get('CI')`).
- [ ] **Step 2: Run to verify failure**.
- [ ] **Step 3: Implement**; then rerun `mcp/scripts/build-catalog.sh` and confirm `git diff --exit-code mcp/src/bizloop_mcp/catalog.json` (no change = hints moved intact).
- [ ] **Step 4: Run tests** → pass; full suite pass.
- [ ] **Step 5: Commit** — `git commit -m "API description served by /api/meta/?include=resources; action hints live on the views"`

---

### Task 8: MCP reads `/api/meta/` live and signs in with a token

**Files:**
- Modify: `mcp/src/bizloop_mcp/client.py` (`Settings.token`; Bearer token path; record `X-Config-Version`)
- Modify: `mcp/src/bizloop_mcp/server.py` (catalog source)
- Modify: `mcp/src/bizloop_mcp/setup_cli.py` (ask for a token)
- Modify: `mcp/README.md`, `docs/mcp/team-guide.html` (token setup)
- Modify: `.github/workflows/ci-cd.yml` (drop the "Catalog matches the API" step; keep `pytest -q mcp/tests`)
- Modify: `mcp/pyproject.toml` (version `0.3.0`)
- Test: `mcp/tests/test_unit.py`

**Interfaces:**
- Consumes: `/api/meta/?include=resources` (Task 7), PATs (Tasks 2–3).
- Produces:
  - `Settings.token: str` from `BIZLOOP_TOKEN` or `BIZLOOP_TOKEN_FILE`; when set, username/password are not required.
  - `BizloopClient.config_version: int | None` updated from every response header.
  - `Tools.catalog() -> dict` (async): returns cached meta resources; refetches when `client.config_version` differs from the cached meta version; on 404 from `/api/meta/` uses the bundled `catalog.json` and sets `self.catalog_source = 'bundled'` (else `'live'`).
  - `whoami` adds `mcp.catalog_source` and `modules`.

- [ ] **Step 1: Write failing tests** (fake API as in the existing tests):
  - `test_token_auth_skips_login`: `BIZLOOP_TOKEN=bzl_x` → no call to `auth/login/`; requests carry `Authorization: Bearer bzl_x`.
  - `test_token_401_is_clear`: 401 with a token → `ToolError` text contains "token" and "revoked or expired".
  - `test_catalog_from_meta`: fake `/api/meta/` returns a resource `deals` with stage enum `['NEW','DEMO']` → `describe_resource('deals')` shows `DEMO`.
  - `test_catalog_refetched_on_version_change`: a response with `X-Config-Version: 8` after meta version 7 → next tool call fetches meta again.
  - `test_old_server_falls_back_to_bundled`: `/api/meta/` 404 → `list_resources` works from `catalog.json`; `whoami()['mcp']['catalog_source'] == 'bundled'`.
  - `test_setup_saves_token_file_private`: `save_token` writes mode `0o600` (adapt the existing password-file test).
- [ ] **Step 2: Run to verify failure**: `cd mcp && pytest -q tests` → failures above.
- [ ] **Step 3: Implement**; setup asks "Paste your access token (Profile → Access tokens)", checks it with `GET /api/auth/me/`, stores it in `token` file next to today's password file, sets `BIZLOOP_TOKEN_FILE`; keeps `--password` flag as fallback for servers without tokens.
- [ ] **Step 4: Run tests** → pass. E2E (optional, needs a local backend): `BIZLOOP_E2E_URL=http://localhost:8765 pytest -q tests/test_e2e.py`.
- [ ] **Step 5: Commit** — `git commit -m "MCP 0.3.0: token sign-in and live catalog from /api/meta/"`

---

### Task 9: Frontend `useMeta`, version-driven refresh and `useChoices`

**Files:**
- Create: `frontend/src/lib/meta.js`
- Modify: `frontend/src/lib/api.js` (read `X-Config-Version` on every response)
- Modify: `frontend/src/main.jsx` (register the version listener with the QueryClient)
- Modify: every importer of `DEAL_STAGES` (find with `grep -rn DEAL_STAGES frontend/src`) to use `useChoices('deal.stage')`; remove `DEAL_STAGES` from `lib/choices.js`

**Interfaces:**
- Consumes: `/api/meta/` (Task 6).
- Produces:
  - `api.js`: `export function onConfigVersion(fn)`; `request()` calls listeners with `Number(res.headers.get('X-Config-Version'))` when present.
  - `meta.js`: `useMeta()` → `useQuery({ queryKey: ['/meta/'], queryFn: () => request('/meta/'), staleTime: Infinity, enabled: authenticated })`; `useChoices(setKey: string, { includeArchived = false } = {}) -> Array<{ value, label, color, meaning }>` with label = `option.label[lang] || t(option.label.en)`; `choiceLabel(setKey, code)` hook variant for badges.
  - `main.jsx`: `onConfigVersion(v => { const m = queryClient.getQueryData(['/meta/']); if (m && v !== m.version) queryClient.invalidateQueries({ queryKey: ['/meta/'] }); })`.

- [ ] **Step 1: Implement** as specified (deal stages are the first migrated set; other sets move in Phase 2).
- [ ] **Step 2: Verify**: `npm run lint && npm run build` → clean. Manual: pipeline kanban and deal form show the same stages as before in EN/FR/AR; in Django shell run `from config.registry import bump; bump()` → next API call triggers one `/api/meta/` request in the network tab.
- [ ] **Step 3: Commit** — `git commit -m "Frontend: useMeta/useChoices; deal stages come from /api/meta/"`

---

### Task 10: Docs and wrap-up

**Files:**
- Modify: `CLAUDE.md` (Layout: `config` app and `mcp/`; Backend architecture: registry, `/api/meta/`, PATs; Commands: MCP tests)
- Modify: `backend/README.md` (`/api/meta/`, tokens)
- Modify: `docs/mcp/LOG.md` (append entry for 2026-12-16 changes)

- [ ] **Step 1: Update docs** as listed.
- [ ] **Step 2: Full verification**: backend suite, `npm run lint && npm run build`, `pytest -q mcp/tests` → all green.
- [ ] **Step 3: Commit** — `git commit -m "Docs: config registry, meta endpoint, access tokens, MCP 0.3"`
