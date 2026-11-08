<!--
Sync Impact Report
- Version change: template → 1.0.0 (initial ratification) → 1.1.0 (VII: local-only AI, 120 GB storage) → 1.2.0 (added VIII. Quality & Performance First)
- Principles defined: I. Server-Enforced Permissions; II. Exact Money; III. Accountable Ownership;
  IV. Traceable Changes; V. Human-Confirmed AI Input; VI. Tested Backend; VII. Lean Self-Hosting;
  VIII. Quality & Performance First
- Added sections: Technology & Platform Constraints; Development Workflow & Quality Gates
- Removed sections: none
- Deferred TODOs: none
-->

# Bizloop CRM Constitution

## Core Principles

### I. Server-Enforced Permissions

Every permission rule MUST be enforced by the backend API. Hiding a button or page in the
frontend is a convenience only, never the control.

- The CEO role MUST have access to every record and action.
- Finance data (money accounts, capital, income, expenses, commissions, payouts, financial
  reports) MUST be readable and writable only by the CEO and Sales roles.
- Every new endpoint MUST declare its permission rule, and that rule MUST be covered by a test
  showing that an unauthorized role is refused.

Rationale: contributors are numerous and change often; money and client data must not depend
on the UI behaving correctly.

### II. Exact Money

Monetary amounts MUST be stored and computed as fixed-point decimals, never floating point.
The default currency is Algerian dinar (DZD / DA). Every amount MUST carry or imply its
currency. Totals shown in reports MUST be reproducible from the stored records.

Rationale: capital, profitability and commission figures drive real payouts.

### III. Accountable Ownership

Every lead, deal, project and task MUST have exactly one accountable owner at all times.
Contributors and reviewers may be many; the owner is one. Reassignment MUST be recorded.

Rationale: Bizloop's operating model is "one accountable owner" for every commitment.

### IV. Traceable Changes

Creation, modification and deletion of finance records, deals, invoices, payments, role
assignments and ownership MUST be written to an audit log (who, what, when, before/after).
Financial records MUST NOT be hard-deleted; they are voided or reversed instead.

Rationale: accountability means being able to answer "what happened and who did it".

### V. Human-Confirmed AI Input

Data produced by voice transcription or AI extraction MUST be shown to the user as an
editable draft and MUST NOT be saved until the user confirms it. The original transcript
SHOULD be kept with the record it produced.

Rationale: speech recognition and AI extraction make mistakes; AI supports accountability,
it does not replace it.

### VI. Tested Backend

Backend behavior MUST be covered by automated tests: permissions, money calculations,
state transitions (pipeline stages, task statuses) and API contracts. A feature is not done
until its tests pass. Frontend tests are encouraged for critical flows (login, forms that
create money records).

Rationale: the existing project has no tests; production use requires them.

### VII. Lean Self-Hosting

The whole system (frontend, backend, database, background jobs) MUST run on a single
self-hosted server with 12 GB of RAM, alongside headroom for the operating system.
Storage budget is 120 GB. Everything, including speech and language models, MUST run
locally; no external AI services. New components MUST justify their memory footprint.

Rationale: Bizloop hosts on its own infrastructure; simplicity keeps it operable.

### VIII. Quality & Performance First

Quality, performance and optimization take priority over delivery speed or feature count.

- Every list endpoint MUST be paginated, and every query path MUST avoid N+1 queries
  (verified by query-count tests on list and detail endpoints).
- API responses for typical requests MUST complete in under 300 ms at the 95th percentile on
  the production server with realistic data (at least 10,000 contacts and 50,000 activities).
- Frontend pages MUST become interactive in under 2 seconds on a mid-range phone over 4G.
  Code MUST be split by route, and bundle size MUST be tracked per release.
- Search MUST return results in under 500 ms on the same data volume.
- Every feature plan MUST state its performance budget and how it will be measured.

Rationale: the user's stated priority is "quality, performance and optimization"; the team
works largely from phones.

## Technology & Platform Constraints

- Backend: Django + Django REST Framework (existing `backend`). Frontend: React + Vite +
  Tailwind (existing `frontend`). The stack is kept; no rewrite in another framework.
- Production database: PostgreSQL. SQLite is acceptable for local development and tests only.
- All existing features (Accounts, Contacts, Activities, lookup tables, dashboard, profile,
  authentication) MUST be preserved or upgraded, never dropped.
- The interface MUST support French, Arabic (right-to-left) and English.
- Deployment MUST be reproducible from versioned configuration (containers or equivalent).
- Secrets MUST come from environment configuration, never from source code.

## Development Workflow & Quality Gates

- Work proceeds feature by feature through Spec Kit: specify → (clarify) → plan → tasks →
  implement. A spec MUST be approved by the user before planning begins.
- Specs describe what and why; technology choices belong in plans.
- Each feature's plan MUST include a Constitution Check against the principles above.
- Database schema changes MUST ship as migrations that preserve existing data.

## Governance

This constitution overrides other development practices for this project. Amendments
require the user's approval, a version bump, and an update to the Sync Impact Report.
Versioning follows semantic rules: MAJOR for removed or redefined principles, MINOR for new
principles or sections, PATCH for wording. Every plan and review MUST verify compliance;
any deviation MUST be justified in the plan's Complexity Tracking section. Runtime guidance
for agents lives in `CLAUDE.md`.

**Version**: 1.2.0 | **Ratified**: 2026-11-08 | **Last Amended**: 2026-11-08
