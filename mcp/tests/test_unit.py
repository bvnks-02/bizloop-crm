"""Unit tests with a fake API (httpx.MockTransport): no backend needed."""
import json

import httpx
import pytest
from mcp import Client

from bizloop_mcp.client import ConfigError, Settings
from bizloop_mcp.server import catalog, create_server

ENV = {'BIZLOOP_USERNAME': 'u', 'BIZLOOP_PASSWORD': 'p'}


def settings(**extra):
    return Settings.from_env({**ENV, **extra})


class FakeApi:
    """Records requests; `routes` maps 'METHOD path' to (status, body)."""

    def __init__(self, routes=None, login_body=None):
        self.calls = []
        self.routes = routes or {}
        self.login_body = login_body or {'access': 'a1', 'refresh': 'r1'}

    def __call__(self, request: httpx.Request):
        path = request.url.path.removeprefix('/api/')
        self.calls.append((request.method, path, dict(request.url.params), request.headers.get('authorization')))
        if path == 'auth/login/':
            return httpx.Response(200, json=self.login_body)
        status, body = self.routes.get(f'{request.method} {path}', (200, {'ok': True}))
        if callable(body):
            status, body = body(request)
        return httpx.Response(status, json=body)


def client_for(api, **extra):
    return Client(create_server(settings(**extra), transport=httpx.MockTransport(api)))


async def call(c, tool, **args):
    r = await c.call_tool(tool, args)
    text = ''.join(getattr(b, 'text', '') for b in r.content)
    return r.is_error, (text if r.is_error else (r.structured_content or json.loads(text)))


# --- configuration ---------------------------------------------------------------------------------------------

def test_requires_credentials():
    with pytest.raises(ConfigError, match='BIZLOOP_USERNAME'):
        Settings.from_env({})


def test_refuses_plain_http_to_a_remote_host():
    with pytest.raises(ConfigError, match='plain http'):
        settings(BIZLOOP_URL='http://app.alpha.openscaler.net:9185')
    assert settings(BIZLOOP_URL='http://localhost:8000').base_url == 'http://localhost:8000'
    assert settings(BIZLOOP_URL='http://h:1', BIZLOOP_ALLOW_INSECURE='1').base_url == 'http://h:1'


def test_strips_api_suffix_and_reads_password_file(tmp_path):
    f = tmp_path / 'pw'
    f.write_text('secret\n')
    s = Settings.from_env({'BIZLOOP_USERNAME': 'u', 'BIZLOOP_PASSWORD_FILE': str(f),
                           'BIZLOOP_URL': 'https://crm.example.com/api/'})
    assert (s.password, s.base_url) == ('secret', 'https://crm.example.com')


# --- catalog ---------------------------------------------------------------------------------------------------

def test_catalog_covers_the_main_resources():
    res = catalog()['resources']
    for name in ('accounts', 'contacts', 'leads', 'deals', 'quotes', 'invoices', 'payments', 'projects', 'tasks',
                 'finance/transactions', 'notifications', 'users'):
        assert name in res, name
    assert res['deals']['actions']['move']['detail'] is True
    assert res['invoices']['actions']['pdf']['file'] is True
    assert 'mine' in res['tasks']['extra_filters']


# --- tools -----------------------------------------------------------------------------------------------------

async def test_tool_set_follows_the_switches():
    async with client_for(FakeApi()) as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert {'create_record', 'update_record', 'run_action'} <= names and 'delete_record' not in names
    async with client_for(FakeApi(), BIZLOOP_READ_ONLY='1') as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert not {'create_record', 'update_record', 'delete_record'} & names
    async with client_for(FakeApi(), BIZLOOP_ALLOW_DELETE='1') as c:
        assert 'delete_record' in {t.name for t in (await c.list_tools()).tools}


async def test_list_records_builds_the_query_and_trims_fields():
    api = FakeApi({'GET tasks/': (200, {'count': 1, 'next': None,
                                        'results': [{'id': 7, 'title': 'T', 'description': 'long'}]})})
    async with client_for(api) as c:
        err, out = await call(c, 'list_records', resource='tasks', filters={'status__in': ['TODO', 'DONE'], 'mine': 1},
                              search='home', fields=['title'])
    assert not err
    assert out['results'] == [{'id': 7, 'title': 'T'}]
    method, path, params, auth = api.calls[-1]
    assert (method, path, auth) == ('GET', 'tasks/', 'Bearer a1')
    assert params == {'status__in': 'TODO,DONE', 'mine': '1', 'page': '1', 'page_size': '25', 'search': 'home'}


async def test_unknown_filter_and_resource_are_refused_locally():
    api = FakeApi()
    async with client_for(api) as c:
        err, text = await call(c, 'list_records', resource='tasks', filters={'password': 'x'})
        assert err and 'cannot be filtered' in text
        err, text = await call(c, 'get_record', resource='admin', id=1)
        assert err and 'Unknown resource' in text
    assert all(p == 'auth/login/' for _, p, _, _ in api.calls) or not api.calls


async def test_expired_access_token_is_refreshed_once():
    seen = []

    def tasks(request):
        seen.append(request.headers['authorization'])
        return (401, {'detail': 'expired'}) if request.headers['authorization'] == 'Bearer a1' else (200, {'id': 3})

    api = FakeApi({'GET tasks/3/': (200, tasks), 'POST auth/refresh/': (200, {'access': 'a2', 'refresh': 'r2'})})
    async with client_for(api) as c:
        err, out = await call(c, 'get_record', resource='tasks', id=3)
    assert not err and out == {'id': 3}
    assert seen == ['Bearer a1', 'Bearer a2']


async def test_errors_are_explained():
    api = FakeApi({'POST deals/': (400, {'title': ['This field is required.']}),
                   'GET finance/reports/pnl/': (403, {'detail': 'You do not have permission.'})})
    async with client_for(api) as c:
        err, text = await call(c, 'create_record', resource='deals', data={})
        assert err and 'title: This field is required.' in text
        err, text = await call(c, 'finance_report', report='pnl')
        assert err and 'Your role may not do this' in text


async def test_must_change_password_is_reported():
    api = FakeApi(login_body={'access': 'a', 'refresh': 'r', 'must_change_password': True})
    async with client_for(api) as c:
        err, text = await call(c, 'whoami')
    assert err and 'new password' in text


async def test_run_action_paths_and_read_only_guard():
    api = FakeApi({'POST deals/5/move/': (200, {'id': 5, 'stage': 'WON'}),
                   'GET deals/pipeline/': (200, [{'stage': 'WON', 'count': 1}])})
    async with client_for(api) as c:
        err, out = await call(c, 'run_action', resource='deals', action='move', id=5, data={'stage': 'WON'})
        assert not err and out['stage'] == 'WON'
        err, out = await call(c, 'run_action', resource='deals', action='pipeline')
        assert not err and out == {'results': [{'stage': 'WON', 'count': 1}]}
        err, text = await call(c, 'run_action', resource='deals', action='move', data={'stage': 'WON'})
        assert err and 'pass id' in text
        err, text = await call(c, 'run_action', resource='invoices', action='pdf', id=1)
        assert err and 'download_file' in text
    async with client_for(FakeApi(), BIZLOOP_READ_ONLY='1') as c:
        err, text = await call(c, 'run_action', resource='deals', action='move', id=5, data={'stage': 'WON'})
        assert err and 'read-only' in text


async def test_download_file_writes_a_safe_name(tmp_path):
    def pdf(request):
        return httpx.Response(200, content=b'%PDF-1.7 x', headers={
            'content-type': 'application/pdf', 'content-disposition': 'inline; filename="../../evil name.pdf"'})

    api = FakeApi()

    def handler(request):
        if request.url.path == '/api/invoices/9/pdf/':
            return pdf(request)
        return api(request)

    server = create_server(settings(BIZLOOP_DOWNLOAD_DIR=str(tmp_path)), transport=httpx.MockTransport(handler))
    async with Client(server) as c:
        err, out = await call(c, 'download_file', resource='invoices', action='pdf', id=9)
    assert not err
    assert out['path'].startswith(str(tmp_path)) and '/' not in out['path'][len(str(tmp_path)) + 1:]
    assert open(out['path'], 'rb').read() == b'%PDF-1.7 x'
