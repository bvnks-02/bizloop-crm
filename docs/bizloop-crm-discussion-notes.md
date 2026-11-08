# Bizloop CRM — Discussion Notes

Running record of the brainstorming conversation before the design document is written.
Legend: **[USER]** = decided/confirmed by the user · **[CLAUDE]** = Claude's proposal, not yet explicitly confirmed · **[OPEN]** = still to decide.

Last updated: 2026-11-08

---

## 1. Goal

- **[USER]** Turn the old academy project (`backend` Django API + `frontend` React app) into a production-ready CRM for Bizloop.
- **[USER]** Keep all current features (Accounts, Contacts, Activities, lookup tables, dashboard, profile, auth).
- **[USER]** Add what successful CRMs have that this one lacks (reference: HubSpot, Pipedrive, Zoho, Odoo CRM).

## 2. Context about Bizloop (from ~/Downloads)

Sources: `bizloop.md`, `Bizloop — Task Workflow & Coordination System.md`, `Bizloop AI — Client Onboarding Guide.pdf`, `Bizloop_Initial_Go_To_Market_Strategy.docx`.

- Algerian studio, three branches: **Engineering & Software**, **Media & Marketing**, **AI Agents / SaaS** (core team).
- Externally: one professional organization, **one accountable owner per project**. Internally: many students / early-career contributors, mostly **commission-based**.
- Principle: **Revenue ≠ Profit ≠ Contributor Compensation**; project economics = revenue, acquisition cost, infrastructure, management, contributor compensation, margin, reinvestment.
- Client funnel (GTM): organic business/tech content → UGC ads (landing page offer **20,000 DA**) → **DM / WhatsApp inquiry** → client brief → payment → production & delivery.
- Flywheel: services → expertise → consulting → AI agents → SaaS.
- Today's task system: **Trello** (Backlog → To Do → In Progress → Review → Done; priorities Urgent / High / Normal; end-of-day states Done / In Progress / Blocked) + **Telegram** digests at **10:00 and 16:00**.
  - Team members get their own tasks.
  - **COO (Amro)** gets a global operational report (role, task, status, progress, deadline, priority, blocker, required action).
  - **HR (Hodaifa)** gets a people/workload report (delays, inactivity, availability).
  - Escalation: member → lead → COO; people issues → HR.
- Leadership: CEO, CTO (Engineering), CMO (Media/Marketing), Head of AI Products; COO, HR.

## 3. Scope — confirmed

- **[USER]** Confirmed Claude's picture: an internal system that tracks every inquiry from first DM to paid client, plus deals in DA, delivered projects, owners and commissions; DZD currency; keep existing features and add the standard CRM features.
- **[USER]** "Add more details and features."
- **[USER]** **CEO has all permissions.**
- **[USER]** Add **financial features**: company capital and expenses, **visible to Sales and CEO only**.

## 4. Feature set (proposed)

### Sales — DM to paid client [CLAUDE]
- Leads inbox: source (Instagram, TikTok, WhatsApp, Facebook, landing-page form, referral) plus campaign / UGC ad attribution.
- Deal pipeline (kanban): New inquiry → Contacted → Brief received → Quote sent → Negotiation → Won / Lost (with a loss reason). Value in DA, branch, one accountable owner, expected close date.
- Service catalog (e.g. Landing page — 20,000 DA) → quotes (PDF) → invoices.
- Payments: partial payments, deposits, outstanding balances.

### Delivery — replaces Trello [CLAUDE]
- A won deal becomes a project with tasks: Backlog → To Do → In Progress → Review → Done, plus Blocked.
- Priority (Urgent / High / Normal), deadline, blocker, % progress.
- Client delivery checklist; internal post-mortem.

### Telegram bot [CLAUDE]
- Personal digests at 10:00 and 16:00; global report for the COO; workload report for HR.
- Instant alerts for new assignments and blockers.

### People & commissions [CLAUDE]
- Contributor profiles (skills, branch).
- Per-project commission: revenue − costs → contributor share; paid / unpaid status.

### Cross-cutting [CLAUDE]
- One timeline per client (calls, WhatsApp notes, meetings, files, status changes), follow-up reminders.
- Global search, CSV import/export, audit log.
- Dashboards: revenue by branch and month, conversion rate by lead source, workload.
- Languages FR / AR / EN; DZD currency.

### Finance — CEO + Sales only [USER asked; details CLAUDE]
- Money accounts (bank, CCP / BaridiMob, cash, partner wallets) with live balances.
- Capital = sum of money-account balances; founder/partner contributions and withdrawals tracked separately from revenue.
- Income: automatic from invoice payments, plus manual entries.
- Expenses: amount, date, category, branch, money account, optional project, receipt photo; recurring expenses. Categories e.g. ads/UGC, tools/subscriptions, hosting, equipment, contributor payouts, rent, taxes.
- Paid commissions become expenses automatically.
- Project profitability: revenue − direct expenses − commissions = margin.
- Reports: monthly P&L, cash flow, spend by category, revenue and margin by branch, customer acquisition cost (ad spend ÷ clients won from that campaign), runway (months of capital left at current spending).
- Optional monthly budgets per category with alerts. Excel/PDF export for the accountant.

### Voice input [USER asked; details CLAUDE]
- **[USER]** A voice model to make data entry easier.
- **[CLAUDE]** A hold-to-talk mic button: speech → transcription → AI pulls out a structured record (expense, lead, activity note, task update) → the user reviews a pre-filled form → save. Nothing is saved without confirmation.
- **[USER]** Mostly quick phone entries (expenses, new leads, call notes, task updates).
- **[USER]** Voice language is **English** (not Darija). Everything, voice model included, is **hosted locally**: 12 GB RAM, 120 GB storage.
- **[USER]** Suggested https://huggingface.co/convaiinnovations/laya. Finding: Laya is a text-classification / decision model (421M params, ~0.8 GB, Apache-2.0, runs on CPU at ~0.2-0.5 s); it does **not** do speech-to-text and never generates text, so it cannot transcribe or fill in fields on its own.
- **[CLAUDE]** Voice pipeline: small English speech-to-text model on CPU (Whisper-class, small/base size, ~0.5-1 GB RAM) → small local language model (~3B parameters, quantized, ~2.5-3 GB RAM) that turns the text into a draft form → user confirms. Laya stays an option for cheap intent routing (expense vs lead vs task) if the language model is too slow. Exact models are chosen in the 006 plan.

## 5. Roles & permissions

- **[USER]** CEO: everything.
- **[USER]** Finance module: CEO + Sales only. **Sales gets the full finance dashboard** (capital, all commissions, payouts, reports).
- **[CLAUDE]** CTO / CMO / Head of AI: everything inside their own branch.
- **[CLAUDE]** COO: all projects and tasks.
- **[CLAUDE]** HR: people and workload, no client money.
- **[CLAUDE]** Sales: leads and deals.
- **[CLAUDE]** Contributor: own tasks only.

## 6. How it gets built [CLAUDE]

- Keep the existing stack: Django + DRF backend, React + Vite + Tailwind frontend; switch to PostgreSQL for production.
- Write a design document first, then build in phases (first: sales pipeline + roles).
- Existing deployment hint: `app.alpha.openscaler.net` is in the backend's `ALLOWED_HOSTS`.

## 6b. Decisions 2026-11-08 (later)

- **[USER]** All of Claude's [CLAUDE] calls so far are accepted ("ur calls are good keep").
- **[USER]** Backend and frontend both hosted on the web, on the user's own infrastructure with **12 GB** (assumed RAM).
- **[USER]** Use the Spec Kit agent skills: https://github.com/dceoy/speckit-agent-skills

## 6c. Process

- **[USER]** Spec Kit adopted (installed in `.claude/skills/speckit-*` and `.specify/`). The Spec Kit specs replace a separate design document; the user approves each spec before `plan` / `implement`.
- **[CLAUDE]** Order: constitution → baseline (existing features) → 001 foundation (real login, roles/permissions, audit log, FR/AR/EN with RTL, DZD) → 002 sales pipeline (leads, deals, catalog, quotes, invoices, payments) → 003 delivery (projects + tasks, replaces Trello) → 004 finance → 005 Telegram digests → 006 voice input.

- **[USER]** "I don't care about order, I care about quality, performance and optimization." → constitution v1.2.0 adds principle VIII (performance budgets: API p95 < 300 ms, pages interactive < 2 s on a phone over 4G, search < 500 ms, no N+1 queries). Feature numbering shifts by one: 001 = baseline of existing features.

## 7. Open questions

- **[OPEN]** Domain name, OS / Docker availability on the server, GPU or CPU only.
- **[OPEN]** Languages actually needed at launch (FR / AR / EN?).
- **[OPEN]** Branding (Bizloop brand strategy PDF not yet read).
- **[OPEN]** Do clients ever log in (client portal), or is it internal only?

## 8. Build status (2026-11-08, end of build)

**Done and verified**
- Backend: 49 API tests pass (permissions, money math, sales flow, CSV import safety, protected deletes, digests, voice, N+1 query counts).
- Performance on PostgreSQL with 10k contacts / 50k activities: every endpoint p95 < 200 ms; search 22 ms.
- Frontend: all pages; lint clean; first load ~100 KB gzipped; headless-Chrome flow test passes; Arabic RTL checked after login.
- Production stack (`backend/docker-compose.prod.yml`): postgres, api, scheduler, nginx web; `--profile voice` (whisper.cpp base.en + llama.cpp Qwen2.5-1.5B, image pinned `server-b12169`); `--profile tls` (Caddy, automatic HTTPS for `DOMAIN`).
- Real voice tested on CPU: drafts in 2–3.5 s, speech transcribed correctly; whole stack ~1.8 GB RAM in use (limits total ~7 GB).
- Old SQLite data: `scripts/import-sqlite.sh` (tested on an old-schema database).
- **[CLAUDE]** Voice model: Qwen2.5-1.5B-Instruct (Apache-2.0) instead of 3B (3B license restricts commercial use).
- **[CLAUDE]** Digests skip Friday + Saturday by default (`DIGEST_SKIP_WEEKDAYS=4,5`).

**Open / for the user**
- Domain, HTTPS choice (Caddy profile or existing proxy), Telegram bot token, real secrets in `.env`.
- Commit to git (nothing committed yet).
- Test leftovers removed with the user's OK (test volumes, test .env files, Docker leftovers). `backend/models/` (1.3 GB voice models, git-ignored) kept for production.
- Translations FR/AR cover every interface string.
- Telegram verified end to end against a stand-in Telegram server (linking, alerts, COO/HR/personal digests); a real bot token still needs a live check with `manage.py send_digests`.
- Login tokens are kept in browser localStorage (standard for SPAs; requires HTTPS and no third-party scripts).
