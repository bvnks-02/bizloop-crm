# Feature Specification: Bizloop Production CRM (002–007)

**Feature Branch**: `002-bizloop-production-crm`
**Created**: 2026-11-08
**Status**: Implemented, awaiting user review (written after the user set the goal "finish the Bizloop CRM and make it production ready" and asked for autonomous execution; it was not approved feature by feature)
**Input**: `docs/bizloop-crm-discussion-notes.md`, baseline `specs/001-existing-crm-baseline/spec.md`

## User Scenarios & Testing

### US1 — Sign in and see only what my role allows (P1)
A team member signs in with username or email. The CEO sees everything; Sales also sees the full finance area; the COO
sees all projects and tasks; HR sees people and workload; CTO, CMO and Head of AI see sales and delivery in their branch;
contributors see their own tasks and the projects and clients they work on.
- **Given** a contributor, **When** they open finance or sales, **Then** they are refused, by the server as well as the screens.
- **Given** a CTO, **When** they list deals, **Then** only Engineering deals (or ones they own) appear.

### US2 — Turn a DM into a paying client (P1)
Sales records an inquiry from Instagram, TikTok, WhatsApp, Facebook, a landing-page form or a referral, with its campaign.
They convert it in one step into an account, contact and deal, move the deal through New → Contacted → Brief → Quote sent →
Negotiation → Won/Lost (with a reason), send a quote built from the service catalog (Landing page 20,000 DA…), turn it into an
invoice, and record partial or full payments into a money account.
- **Given** a won deal, **Then** a project with the same owner exists.
- **Given** an issued invoice of 22,610 DA and a 10,000 DA payment, **Then** it shows "Partially paid", 12,610 DA due, and the cash account rises by 10,000 DA.

### US3 — Deliver the work without Trello (P1)
Projects have one accountable owner, members, a delivery checklist and an internal post-mortem. Tasks move Backlog → To Do →
In Progress → Review → Done, or Blocked with a stated blocker; they carry priority (Urgent/High/Normal), deadline, progress
and comments. Assignees update status and progress; managers assign.
- **Given** a task moved to Blocked, **Then** the COO and the project owner are notified immediately.

### US4 — Know the company's money (P1, CEO + Sales)
Money accounts (bank, CCP/BaridiMob, cash, partner wallets) with live balances; capital contributions and withdrawals kept
apart from income; expenses with category, branch, project, campaign and a private receipt; transfers; recurring
expenses; monthly budgets with alerts; commissions per project (paying one records an expense); reports: P&L, cash flow,
spend by category, branch margins, project profitability, cost per client won, runway; Excel export. Records are voided,
never deleted.

### US5 — Twice-daily task updates on Telegram (P2)
Everyone linked to the bot gets their tasks at 10:00 and 16:00 (Algiers); the COO also gets the organisation-wide view with
required actions; HR gets workload, delays and inactivity. New assignments, blockers and follow-up reminders arrive instantly.

### US6 — Speak instead of typing (P2)
A user taps the mic, says "I paid 3,000 dinars for hosting from the cash box" in English, reviews the pre-filled expense form
and confirms. Leads, call notes, new tasks and task progress work the same way. Nothing is saved without confirmation; all
models run on Bizloop's server.

### US7 — Everyday CRM comfort (P2)
One search box for every record type; quick-add from anywhere; activity timelines with follow-up reminders; CSV import and
export; French, Arabic (right-to-left) and English; dark mode; works on phones.

### Edge cases
- Deleting an account that has invoices, or a project with commissions → refused with an explanation; nothing is logged as deleted.
- Paying more than the balance due, paying a draft or void invoice, or paying a commission twice → refused.
- Recurring expense on the 31st → stays on month-end (Feb 28, Mar 31…), created exactly once per period.
- Digest slot missed while the server was down → runs within 30 minutes of the slot, never twice; skipped on configured weekend days.
- A CSV with one bad row → nothing is imported, errors list the line numbers.

## Requirements

- **FR-001** Every permission MUST be enforced by the API (role + branch scoping); the CEO MUST have every permission; finance MUST be CEO + Sales only.
- **FR-002** Every lead, deal, project and task MUST have exactly one owner; reassignment MUST notify the new owner.
- **FR-003** Creates, updates, deletes and voids MUST be recorded in an audit log readable by the CEO.
- **FR-004** Money MUST be exact decimals in DZD; balances, profit and commissions MUST be reproducible from stored records.
- **FR-005** Quotes and invoices MUST be numbered sequentially per year (Q-2026-0001, INV-2026-0001) and printable as PDF.
- **FR-006** Receipts MUST only be downloadable by finance roles.
- **FR-007** Voice and AI output MUST be a draft until the user confirms it; the transcript MUST be kept with the record.
- **FR-008** All features of baseline 001 MUST keep working, backed by real stored data.
- **FR-009** The interface MUST offer English, French and Arabic (RTL).
- **FR-010** The system MUST run entirely on one self-hosted 12 GB server, including the voice models.

## Success Criteria

- **SC-001** API p95 < 300 ms and search < 500 ms with 10,000 contacts and 50,000 activities. *(Measured: all endpoints p95 < 200 ms; search 22 ms.)*
- **SC-002** First page load < 2 s on a mid-range phone over 4G. *(Initial JavaScript ≈ 100 KB gzipped; every page lazy-loaded.)*
- **SC-003** A DM can become a paid invoice in under 3 minutes of clicks. *(End-to-end browser test covers this path.)*
- **SC-004** Data from the old SQLite deployment survives the move to PostgreSQL. *(`scripts/import-sqlite.sh`, tested on an old-schema database.)*

## Assumptions
- Voice is English only; the language model is Qwen2.5-1.5B-Instruct (Apache-2.0) because the 3B model's license restricts commercial use.
- The weekend for digests defaults to Friday and Saturday (`DIGEST_SKIP_WEEKDAYS`).
- Clients do not log in; there is no client portal.
- HTTPS is provided by the `tls` profile (Caddy) or the server's existing reverse proxy.
