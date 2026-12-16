# Bizloop CRM MCP server

Connects AI agents (Claude Code, Claude Desktop, opencode, Cursor, Codex, anything that speaks MCP) to the Bizloop
CRM. The agent acts **as you**: it signs in with your CRM login, so it sees and changes exactly what your role allows
in the web app, and every change lands in the audit log under your name.

## Quick setup (one command)

Needs [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and SSH access to this GitHub repo (see Requirements).

```bash
uvx --refresh --from "git+ssh://git@github.com/bvnks-02/bizloop-crm.git#subdirectory=mcp" bizloop-mcp-setup
```

It asks for your CRM login, checks it once, saves the password to a file only you can read
(`~/.config/bizloop/password`), installs the server (`uv tool install`), and adds it to every agent it finds:
Claude Code, Claude Desktop, Cursor, opencode, Codex. Existing configs are merged (a `.bak-bizloop` copy is kept); files with comments are left alone.
Options: `--read-only`, `--clients claude-code,opencode`, `--ref <branch>`. Run it again after a password change.

The manual setup per agent follows below.

## What the agent can do

| Tool | What it does |
|------|--------------|
| `whoami` | Your user, role, branch and permissions. Agents call it first. |
| `search` | One query across clients, contacts, leads, deals, projects, tasks and documents |
| `dashboard` | Your role's dashboard (pipeline, overdue items, follow-ups) |
| `my_tasks` | Tasks assigned to you, by due date (`overdue_only` available) |
| `list_resources` / `describe_resource` | Every resource, with its fields, required values, enum choices, filters and actions |
| `list_records` / `get_record` | Any list with filters, search, ordering, pages, and `fields` to keep answers short |
| `create_record` / `update_record` | Create, or change only the given fields (PATCH) |
| `run_action` | Lead → convert, deal → move (WON creates the project), quote → to-invoice, invoice → issue/void, payment → void, commission → approve/pay, task → comments, tasks board, deals pipeline, … |
| `finance_report` | summary, pnl, cashflow, categories, branches, acquisition, projects (CEO and Sales) |
| `my_commissions` | Your own commissions and payouts |
| `download_file` | Quote/invoice/credit-note PDFs, receipts, CSV/XLSX exports, saved to `~/Downloads/bizloop` |
| `delete_record` | Only when you turn it on (`BIZLOOP_ALLOW_DELETE=1`). Financial records are voided, never deleted. |

Resources: accounts, contacts, activities, leads, deals, campaigns, services, quotes, invoices, payments,
credit-notes, refunds, projects, tasks, checklist-items, finance (accounts, categories, transactions, recurring,
budgets, commissions), notifications, users, audit-log, and the lookup lists.

## Requirements

- [`uv`](https://docs.astral.sh/uv/getting-started/installation/) (it brings Python):
  `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Read access to `github.com/bvnks-02/bizloop-crm` over SSH (the repo is private): `ssh -T git@github.com` must greet you.
- Your Bizloop CRM username (or email) and password. If the web app asks you to choose a new password at first
  sign-in, do that there first.

Install the server once (the setup command does this for you):

```bash
uv tool install --force "git+ssh://git@github.com/bvnks-02/bizloop-crm.git#subdirectory=mcp"
which bizloop-mcp        # e.g. /home/you/.local/bin/bizloop-mcp; the configs below use this path
```

Update later with `uv tool upgrade bizloop-mcp`, then restart your agent. Do not point agents at
`uvx --from git+ssh://...` directly: it checks GitHub on every start, and opencode gives up on slow starts.

## Settings (environment variables)

| Variable | Default | Meaning |
|----------|---------|---------|
| `BIZLOOP_USERNAME` | (required) | Your CRM username or email |
| `BIZLOOP_PASSWORD` | (required) | Your CRM password. Or `BIZLOOP_PASSWORD_FILE` = path to a file that holds it (`chmod 600`) |
| `BIZLOOP_URL` | `https://bizloop-crm.vercel.app` | The CRM address. Plain `http://` is refused except for localhost (`BIZLOOP_ALLOW_INSECURE=1` overrides) |
| `BIZLOOP_READ_ONLY` | off | `1` = the agent can only read: no create/update tools, no POST actions |
| `BIZLOOP_ALLOW_DELETE` | off | `1` = add the `delete_record` tool |
| `BIZLOOP_DOWNLOAD_DIR` | `~/Downloads/bizloop` | Where `download_file` saves files |
| `BIZLOOP_TIMEOUT` | `60` | Seconds per request |

Your password ends up in a local config file. Keep that file private: prefer `BIZLOOP_PASSWORD_FILE`, and never
commit a config that contains it (use user-level config, not a project file in a repo). A wrong password is tried
**once** per server start, then the server stops trying, so it cannot lock your account (5 failures in 15 minutes do).

## Claude Code

```bash
claude mcp add bizloop -s user \
  -e BIZLOOP_USERNAME=you@bizloop.dz -e BIZLOOP_PASSWORD_FILE=$HOME/.config/bizloop/password \
  -- "$(which bizloop-mcp)"
claude mcp get bizloop      # Status: ✔ Connected
```

`-s user` makes it available in every project and keeps it out of any repo.

## Claude Desktop

Settings → Developer → Edit Config (`claude_desktop_config.json`), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "bizloop": {
      "command": "/Users/you/.local/bin/bizloop-mcp",
      "env": {
        "BIZLOOP_USERNAME": "you@bizloop.dz",
        "BIZLOOP_PASSWORD_FILE": "/Users/you/.config/bizloop/password"
      }
    }
  }
}
```

Use the full path from `which bizloop-mcp`: Claude Desktop does not read your shell's PATH.

## opencode

In `~/.config/opencode/opencode.json` (all projects) or a project's `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "bizloop": {
      "type": "local",
      "command": ["/home/you/.local/bin/bizloop-mcp"],
      "environment": {
        "BIZLOOP_USERNAME": "you@bizloop.dz",
        "BIZLOOP_PASSWORD_FILE": "/home/you/.config/bizloop/password"
      },
      "enabled": true,
      "protocol": "legacy"
    }
  }
}
```

Check: `opencode mcp list` shows `✓ bizloop connected`. Keep `"protocol": "legacy"`: without it opencode first
probes a newer protocol with a short timeout, and when several servers start at once it can miss the reply and fail
with "the initialize handshake is not accepted". If an older opencode rejects the `protocol` key, remove that line.

## Cursor

`~/.cursor/mcp.json` (all projects) takes the same `mcpServers` block as Claude Desktop above.

## Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.bizloop]
command = "/home/you/.local/bin/bizloop-mcp"
env = { BIZLOOP_USERNAME = "you@bizloop.dz", BIZLOOP_PASSWORD_FILE = "/home/you/.config/bizloop/password" }
```

## Not supported yet: claude.ai in the browser and the mobile apps

Those only take remote MCP servers (an HTTPS URL with OAuth sign-in). This server runs on your own computer
(stdio). A hosted version needs a sign-in flow on the CRM side; see "Next steps" in `docs/mcp/LOG.md`.

## Things to know

- **Permissions are the CRM's.** A 403 means your role may not do it; the MCP adds no rights. Contributors see
  only their tasks and projects; finance (quotes, invoices, payments, reports) is CEO and Sales only.
- **Deployed version.** Endpoints added after the live deploy answer 404 with a note saying so (as of 2026-12-13,
  production lacks credit notes, refunds, recurring proposals, company settings and `my_commissions`).
- **Confirm writes.** The server instructions tell the agent to confirm with you before moving money, changing a
  deal stage, issuing or voiding a document, or deleting. Clients that ask before every tool call (Claude Code,
  Claude Desktop) add a second check; leave that on for `create_record`, `update_record` and `run_action`.
- Signing out everywhere or changing your password in the web app ends the MCP's session too; the server signs in
  again with the configured password on its next call.

## Development

```bash
cd mcp
uv venv && uv pip install -e ".[test]"
.venv/bin/pytest -q                      # unit tests (fake API)
```

The tool catalog (`src/bizloop_mcp/catalog.json`) is generated from the backend, because production serves
`/api/schema/` to admins only. **Regenerate it after any API change** (CI fails when it is stale):

```bash
mcp/scripts/build-catalog.sh             # uses backend/.venv
```

Custom-action notes (request bodies the generated schema gets wrong) and hand-read query parameters live in
`scripts/build_catalog.py` (`ACTION_HINTS`, `EXTRA_FILTERS`).

### End-to-end test against a real backend

On a throwaway database (it writes records):

```bash
cd backend
export DJANGO_DEBUG=1 DATABASE_URL=sqlite:////tmp/mcp-e2e.sqlite3
.venv/bin/python manage.py migrate
BIZLOOP_CEO_USERNAME=ceo BIZLOOP_CEO_PASSWORD=Ceo-pass-123 .venv/bin/python manage.py bootstrap
.venv/bin/python manage.py shell -c "
from django.contrib.auth.models import User; from core.models import Profile
Profile.objects.filter(user__username='ceo').update(must_change_password=False)
u = User.objects.create_user('dev1', 'd@x.dz', 'Dev-pass-123'); p, _ = Profile.objects.get_or_create(user=u)
p.role = 'CONTRIBUTOR'; p.save()"
JWT_ACCESS_MINUTES=1 .venv/bin/python manage.py runserver 127.0.0.1:8765 &

cd ../mcp
BIZLOOP_E2E_URL=http://127.0.0.1:8765 BIZLOOP_E2E_CEO=ceo:Ceo-pass-123 BIZLOOP_E2E_CONTRIBUTOR=dev1:Dev-pass-123 \
  BIZLOOP_E2E_SLOW=1 .venv/bin/pytest -q tests/test_e2e.py
```

It covers the sales-to-delivery flow (account → deal → WON → project → task → contributor updates and comments),
quote PDF download, role refusals, read-only mode, a bad password tried only once, and token refresh.
