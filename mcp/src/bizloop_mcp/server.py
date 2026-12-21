"""Bizloop CRM MCP server (stdio).

Tools act as the configured CRM user. What the user may see and change is decided by the CRM, not here; this layer
only limits which endpoints exist (the bundled catalog), adds read-only and no-delete switches, and turns API errors
into messages an agent can act on.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date
from functools import cache
from importlib import resources
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import __version__
from .client import ApiError, BizloopClient, ConfigError, Settings

REPORTS = ('summary', 'pnl', 'cashflow', 'categories', 'branches', 'acquisition', 'projects')
MAX_PAGE_SIZE = 100

INSTRUCTIONS = """Bizloop CRM: leads, deals, quotes, invoices, payments, clients (accounts/contacts/activities),
projects and tasks, company finance and notifications. You act as the signed-in user: the CRM applies that user's
role (CEO, SALES, COO, HR, CTO/CMO/HEAD_AI branch heads, CONTRIBUTOR), so a 403 means the role may not do it.

How to work:
- Start with `whoami` to learn the role and permissions. Use `search` for a name or number across records.
- Before creating or updating a record, call `describe_resource` for its writable fields, required fields and enum
  values. Foreign keys are integer ids: find people with list_records(resource="users", ...) or
  run_action(resource="users", action="mini"); find clients with list_records(resource="accounts", search=...).
- Money is DZD, sent and returned as decimal strings ("20000.00"). Dates are YYYY-MM-DD, datetimes ISO 8601.
- Financial records are voided with a reason (run_action ... "void"), never deleted.
- Confirm with the user before any write that moves money, changes a deal stage, issues/voids a document or
  deletes anything.
"""

RO = ToolAnnotations(read_only_hint=True, open_world_hint=True)
WRITE = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)

ResourceName = Annotated[str, Field(description='Resource path from list_resources, e.g. "deals", "tasks", '
                                                '"finance/transactions".')]
RecordId = Annotated[int, Field(description='Record id.', ge=1)]
FilterValue = str | int | float | bool | list[str | int]


@cache
def catalog() -> dict:
    """The bundled API description: the fallback for a CRM that predates /api/meta/."""
    return json.loads(resources.files(__package__).joinpath('catalog.json').read_text(encoding='utf-8'))


def get_res(cat: dict, name: str) -> dict:
    name = name.strip().strip('/')
    res = cat.get(name)
    if res is None:
        if name in catalog()['resources']:  # exists in the API, left out of this user's /api/meta/
            raise ToolError(f'Your role may not do this (403): {name} is not available to your CRM role.')
        raise ToolError(f'Unknown resource {name!r}. Known: {", ".join(sorted(cat))}.')
    return res


def require(cat: dict, res_name: str, op: str):
    ops = get_res(cat, res_name)['operations']
    if op not in ops:
        raise ToolError(f'{res_name} does not support {op}. It supports: {", ".join(ops)}.')


def query_value(v: FilterValue) -> str:
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, list):
        return ','.join(str(x) for x in v)
    return str(v)


def build_params(cat: dict, res_name: str, filters: dict[str, FilterValue] | None) -> dict[str, str]:
    res = get_res(cat, res_name)
    allowed = set(res['filters']) | set(res['extra_filters'])
    params = {}
    for k, v in (filters or {}).items():
        if k not in allowed:
            raise ToolError(f'{res_name} cannot be filtered by {k!r}. Filters: {", ".join(sorted(allowed)) or "none"}.'
                            ' Use search for free text.')
        params[k] = query_value(v)
    return params


def project(item: Any, fields: list[str] | None) -> dict:
    if not fields or not isinstance(item, dict):
        return item
    return {k: item[k] for k in ['id', *fields] if k in item}


class Tools:
    """The tools, bound to one client. Built by create_server()."""

    def __init__(self, client: BizloopClient):
        self.client = client
        self._catalog: dict | None = None
        self._catalog_version: int | None = None
        self.catalog_source: str | None = None  # 'live' (/api/meta/) or 'bundled' (catalog.json)
        self.modules: dict | None = None

    async def catalog(self) -> dict:
        """Resources as the CRM describes them for this user, refetched when X-Config-Version moves."""
        if self._catalog is not None and (self.client.config_version is None
                                          or self.client.config_version == self._catalog_version):
            return self._catalog
        try:
            meta = await self.client.request('GET', 'meta/', params={'include': 'resources'})
        except ApiError as e:
            if e.status != 404:
                raise ToolError(str(e)) from None
            meta = None
        except Exception as e:  # network, timeout, TLS
            raise ToolError(f'Could not reach the CRM at {self.client.settings.base_url}: {type(e).__name__}: {e}') \
                from None
        if isinstance(meta, dict) and isinstance(meta.get('resources'), dict):
            self._catalog, self.catalog_source = meta['resources'], 'live'
            self._catalog_version, self.modules = meta.get('version'), meta.get('modules')
        else:  # a CRM version without /api/meta/
            self._catalog, self.catalog_source = catalog()['resources'], 'bundled'
            self._catalog_version, self.modules = self.client.config_version, None
        return self._catalog

    async def call(self, method: str, path: str, **kw) -> dict:
        try:
            data = await self.client.request(method, path, **kw)
            # One JSON object per result keeps clients from splitting a list into one block per item.
            return {'results': data} if isinstance(data, list) else data
        except ApiError as e:
            raise ToolError(str(e)) from None
        except Exception as e:  # network, timeout, TLS
            raise ToolError(f'Could not reach the CRM at {self.client.settings.base_url}: {type(e).__name__}: {e}') \
                from None

    # --- discovery -------------------------------------------------------------------------------------------

    async def whoami(self) -> dict:
        """The signed-in CRM user: name, role, branch and permission flags. Call this first."""
        me = await self.call('GET', 'auth/me/')
        await self.catalog()
        s = self.client.settings
        me['modules'] = self.modules
        me['mcp'] = {'server': s.base_url, 'read_only': s.read_only, 'delete_enabled': s.allow_delete,
                     'mcp_version': __version__, 'catalog_source': self.catalog_source,
                     'auth': 'token' if s.token else 'password'}
        return me

    async def list_resources(self) -> dict:
        """Every CRM resource this server can reach, with its operations and custom actions."""
        cat = await self.catalog()
        return {'results': [{'resource': name, 'description': r['description'], 'operations': r['operations'],
                             'actions': sorted(r['actions'])} for name, r in sorted(cat.items())]}

    async def describe_resource(self, resource: ResourceName) -> dict:
        """Fields (type, required, enum values, read-only), filters, search fields, ordering and actions of a
        resource. Read it before create_record, update_record or run_action."""
        res = get_res(await self.catalog(), resource)
        return {'resource': resource.strip('/'), **res}

    # --- reads -----------------------------------------------------------------------------------------------

    async def list_records(
        self,
        resource: ResourceName,
        filters: Annotated[dict[str, FilterValue] | None, Field(
            description='Exact-match filters from describe_resource, e.g. {"stage": "WON"}, '
                        '{"status__in": ["TODO", "IN_PROGRESS"]}, {"date__gte": "2026-01-01"}, {"mine": 1}.')] = None,
        search: Annotated[str | None, Field(description='Free-text search over the resource search fields.')] = None,
        ordering: Annotated[str | None, Field(description='Field to sort by, "-" prefix for descending.')] = None,
        page: Annotated[int, Field(ge=1)] = 1,
        page_size: Annotated[int, Field(ge=1, le=MAX_PAGE_SIZE)] = 25,
        fields: Annotated[list[str] | None, Field(
            description='Keep only these keys of each record (id is always kept) to save context.')] = None,
    ) -> dict:
        """List records of a resource, newest or best-ranked first, scoped to what your role may see."""
        cat = await self.catalog()
        require(cat, resource, 'list')
        params = build_params(cat, resource, filters)
        params.update(page=str(page), page_size=str(page_size))
        if search:
            params['search'] = search
        if ordering:
            params['ordering'] = ordering
        data = await self.call('GET', f'{resource.strip("/")}/', params=params)
        items = data.get('results', []) if isinstance(data, dict) else []
        return {'count': data.get('count', len(items)), 'page': page, 'has_more': bool(data.get('next')),
                'results': [project(r, fields) for r in items]}

    async def get_record(self, resource: ResourceName, id: RecordId) -> dict:
        """One record by id, with its nested details (lines, payments, assignee...)."""
        require(await self.catalog(), resource, 'retrieve')
        return await self.call('GET', f'{resource.strip("/")}/{id}/')

    async def search(self, q: Annotated[str, Field(min_length=2, description='Name, email, phone or number.')]) -> dict:
        """Search across clients, contacts, leads, deals, projects, tasks and documents at once."""
        return await self.call('GET', 'search/', params={'q': q})

    async def dashboard(self) -> dict:
        """The signed-in user's dashboard: counts, pipeline, overdue items and follow-ups for their role."""
        return await self.call('GET', 'dashboard/')

    async def my_tasks(
        self,
        status: Annotated[list[Literal['BACKLOG', 'TODO', 'IN_PROGRESS', 'REVIEW', 'BLOCKED', 'DONE']] | None,
                          Field(description='Only these statuses. Default: everything not DONE.')] = None,
        overdue_only: bool = False,
    ) -> dict:
        """Tasks assigned to me, by due date."""
        statuses = status or ['BACKLOG', 'TODO', 'IN_PROGRESS', 'REVIEW', 'BLOCKED']
        filters: dict[str, FilterValue] = {'mine': 1, 'status__in': list(statuses)}
        if overdue_only:
            filters['overdue'] = 1
        return await self.list_records('tasks', filters=filters, ordering='due_at', page_size=MAX_PAGE_SIZE,
                                       fields=['title', 'status', 'priority', 'progress', 'due_at', 'is_overdue',
                                               'project', 'project_name', 'blocker'])

    async def finance_report(
        self,
        report: Literal[REPORTS],
        start: Annotated[date | None, Field(description='Default: start of the month 11 months ago.')] = None,
        end: Annotated[date | None, Field(description='Default: today.')] = None,
        kind: Annotated[Literal['EXPENSE', 'INCOME'], Field(description='Only for the categories report.')] = 'EXPENSE',
    ) -> dict:
        """Finance reports (CEO and Sales only): summary (balances, runway), pnl, cashflow, categories,
        branches, acquisition (CAC per channel), projects (margin per project)."""
        params = {'kind': kind}
        if start:
            params['start'] = start.isoformat()
        if end:
            params['end'] = end.isoformat()
        return await self.call('GET', f'finance/reports/{report}/', params=params)

    async def my_commissions(self) -> dict:
        """My own commissions: base, amount, status and payouts."""
        return await self.call('GET', 'me/commissions/')

    # --- writes ----------------------------------------------------------------------------------------------

    def _check_write(self):
        if self.client.settings.read_only:
            raise ToolError('This MCP server runs read-only (BIZLOOP_READ_ONLY=1).')

    async def create_record(
        self,
        resource: ResourceName,
        data: Annotated[dict[str, Any], Field(description='Field values from describe_resource. Ids for links; '
                                                          'money as strings.')],
    ) -> dict:
        """Create a record. Returns the saved record; field errors come back as "field: message"."""
        self._check_write()
        require(await self.catalog(), resource, 'create')
        return await self.call('POST', f'{resource.strip("/")}/', json=data)

    async def update_record(
        self,
        resource: ResourceName,
        id: RecordId,
        data: Annotated[dict[str, Any], Field(description='Only the fields to change.')],
    ) -> dict:
        """Change some fields of a record (PATCH: other fields stay as they are)."""
        self._check_write()
        require(await self.catalog(), resource, 'update')
        if not data:
            raise ToolError('Nothing to change: data is empty.')
        return await self.call('PATCH', f'{resource.strip("/")}/{id}/', json=data)

    async def delete_record(self, resource: ResourceName, id: RecordId) -> dict:
        """Delete a record for good. Financial records cannot be deleted: void them with run_action instead."""
        self._check_write()
        if not self.client.settings.allow_delete:
            raise ToolError('Deleting is turned off for this MCP server (set BIZLOOP_ALLOW_DELETE=1 to allow it).')
        require(await self.catalog(), resource, 'delete')
        await self.call('DELETE', f'{resource.strip("/")}/{id}/')
        return {'deleted': True, 'resource': resource, 'id': id}

    async def run_action(
        self,
        resource: ResourceName,
        action: Annotated[str, Field(description='Action name from describe_resource, e.g. "move", "convert", '
                                                 '"issue", "void", "pay", "comments", "board", "pipeline".')],
        id: Annotated[int | None, Field(description='Record id, for actions on one record.', ge=1)] = None,
        data: Annotated[dict[str, Any] | None, Field(description='Request body for POST actions.')] = None,
        filters: Annotated[dict[str, FilterValue] | None, Field(
            description='Query filters for list-level GET actions such as board or pipeline.')] = None,
        method: Annotated[Literal['GET', 'POST'] | None, Field(
            description='Only for actions that accept both (comments: GET lists, POST adds).')] = None,
    ) -> dict:
        """Run a resource's custom action: convert a lead, move a deal, issue/void an invoice, pay a commission,
        comment on a task, read a kanban board or pipeline. describe_resource lists each one with its body."""
        res_name = resource.strip('/')
        cat = await self.catalog()
        act = get_res(cat, res_name)['actions'].get(action)
        if act is None:
            raise ToolError(f'{res_name} has no action {action!r}. Actions: '
                            f'{", ".join(sorted(get_res(cat, res_name)["actions"])) or "none"}.')
        if act.get('file'):
            raise ToolError(f'{action} returns a file: use download_file.')
        verb = method or ('POST' if data is not None and 'POST' in act['methods'] else act['methods'][0])
        if verb not in act['methods']:
            raise ToolError(f'{action} accepts {", ".join(act["methods"])}, not {verb}.')
        if verb == 'POST':
            self._check_write()
        if act['detail'] and id is None:
            raise ToolError(f'{action} acts on one record: pass id.')
        if not act['detail'] and id is not None:
            raise ToolError(f'{action} acts on the whole list: leave id out.')
        path = f'{res_name}/{id}/{action}/' if act['detail'] else f'{res_name}/{action}/'
        params = build_params(cat, res_name, filters) if filters else None
        return await self.call(verb, path, params=params, json=(data or {}) if verb == 'POST' else None)

    async def download_file(
        self,
        resource: ResourceName,
        action: Annotated[Literal['pdf', 'receipt', 'export', 'export-xlsx'], Field(
            description='pdf (quotes, invoices, credit-notes), receipt (finance/transactions), export (CSV of a '
                        'list), export-xlsx (finance/transactions).')],
        id: Annotated[int | None, Field(ge=1, description='Record id for pdf and receipt.')] = None,
        filters: dict[str, FilterValue] | None = None,
    ) -> dict:
        """Download a PDF, receipt or export to the local download folder and return its path."""
        res_name = resource.strip('/')
        cat = await self.catalog()
        act = get_res(cat, res_name)['actions'].get(action)
        if not act or not act.get('file'):
            raise ToolError(f'{res_name} has no file action {action!r}.')
        if act['detail'] and id is None:
            raise ToolError(f'{action} needs the record id.')
        path = f'{res_name}/{id}/{action}/' if act['detail'] else f'{res_name}/{action}/'
        params = build_params(cat, res_name, filters) if filters else None
        r = await self.call('GET', path, params=params, raw=True)
        name = _filename(r.headers.get('content-disposition', ''), f'{res_name.replace("/", "-")}-{id or action}')
        folder = self.client.settings.download_dir
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / name
        target.write_bytes(r.content)
        return {'path': str(target), 'bytes': len(r.content), 'content_type': r.headers.get('content-type')}


def _filename(disposition: str, fallback: str) -> str:
    m = re.search(r"filename\*=UTF-8''([^;]+)", disposition) or re.search(r'filename="?([^";]+)"?', disposition)
    name = m.group(1) if m else fallback
    from urllib.parse import unquote
    name = re.sub(r'[^\w.\- ]', '_', unquote(name)).strip(' .') or fallback
    return name[:120]


READ_TOOLS = ('whoami', 'list_resources', 'describe_resource', 'list_records', 'get_record', 'search', 'dashboard',
              'my_tasks', 'finance_report', 'my_commissions', 'download_file')
WRITE_TOOLS = ('create_record', 'update_record', 'run_action')


def create_server(settings: Settings, transport=None) -> MCPServer:
    client = BizloopClient(settings, transport=transport)
    tools = Tools(client)
    server = MCPServer(name='bizloop', title='Bizloop CRM', version=__version__, instructions=INSTRUCTIONS)
    for name in READ_TOOLS:
        server.add_tool(getattr(tools, name), name=name, annotations=RO)
    if settings.read_only:
        # run_action stays for GET actions (board, pipeline, comments list); POST is refused inside.
        server.add_tool(tools.run_action, name='run_action', annotations=RO)
    else:
        for name in WRITE_TOOLS:
            server.add_tool(getattr(tools, name), name=name, annotations=WRITE)
        if settings.allow_delete:
            server.add_tool(tools.delete_record, name='delete_record', annotations=DESTRUCTIVE)
    server.bizloop_client = client  # for tests
    return server


def main():
    import logging
    logging.getLogger('httpx').setLevel(logging.WARNING)  # request lines would flood the client's MCP log
    try:
        settings = Settings.from_env()
    except ConfigError as e:
        print(f'bizloop-mcp: {e}', file=sys.stderr)
        sys.exit(2)
    create_server(settings).run('stdio')
