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
    # Only sign-in and the catalog lookup: the refused calls never reached the CRM.
    assert {p for _, p, _, _ in api.calls} <= {'auth/login/', 'meta/'}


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


# --- personal access token and live catalog (spec 003 §7.5) ----------------------------------------------------

TOKEN_ENV = {'BIZLOOP_TOKEN': 'bzl_x'}


def token_client(api, **extra):
    s = Settings.from_env({**TOKEN_ENV, **extra})
    return Client(create_server(s, transport=httpx.MockTransport(api)))


def test_token_replaces_username_and_password(tmp_path):
    assert Settings.from_env(TOKEN_ENV).token == 'bzl_x'
    f = tmp_path / 'token'
    f.write_text('bzl_from_file\n')
    assert Settings.from_env({'BIZLOOP_TOKEN_FILE': str(f)}).token == 'bzl_from_file'


async def test_token_auth_skips_login():
    api = FakeApi({'GET tasks/3/': (200, {'id': 3})})
    async with token_client(api) as c:
        err, out = await call(c, 'get_record', resource='tasks', id=3)
    assert not err and out == {'id': 3}
    assert all(p != 'auth/login/' for _, p, _, _ in api.calls)
    assert {auth for *_, auth in api.calls} == {'Bearer bzl_x'}


async def test_token_401_is_clear():
    api = FakeApi({'GET tasks/3/': (401, {'detail': 'This access token is unknown, revoked or expired.'})})
    async with token_client(api) as c:
        err, text = await call(c, 'get_record', resource='tasks', id=3)
    assert err and 'token' in text and 'revoked or expired' in text
    assert [p for _, p, _, _ in api.calls].count('tasks/3/') == 1  # no refresh, no retry


def live_meta(version, stages):
    res = json.loads(json.dumps(catalog()['resources']))
    res['deals']['fields']['stage']['enum'] = stages
    return {'version': version, 'modules': {'sales': True, 'voice': False}, 'resources': res}


class VersionedApi(FakeApi):
    """Adds X-Config-Version to every response, like the CRM's middleware."""

    def __init__(self, routes, version=7):
        super().__init__(routes)
        self.version = version

    def __call__(self, request):
        r = super().__call__(request)
        r.headers['X-Config-Version'] = str(self.version)
        return r


async def test_catalog_from_meta():
    api = VersionedApi({'GET meta/': (200, live_meta(7, ['NEW', 'DEMO']))})
    async with token_client(api) as c:
        err, out = await call(c, 'describe_resource', resource='deals')
        assert not err and out['fields']['stage']['enum'] == ['NEW', 'DEMO']
        err, me = await call(c, 'whoami')
    assert me['mcp']['catalog_source'] == 'live' and me['modules']['voice'] is False
    meta_calls = [params for _, p, params, _ in api.calls if p == 'meta/']
    assert meta_calls == [{'include': 'resources'}]


async def test_catalog_refetched_on_version_change():
    metas = iter([live_meta(7, ['NEW']), live_meta(8, ['NEW', 'DEMO'])])
    api = VersionedApi({'GET meta/': (200, lambda r: (200, next(metas)))})
    async with token_client(api) as c:
        err, out = await call(c, 'describe_resource', resource='deals')
        assert out['fields']['stage']['enum'] == ['NEW']
        api.version = 8  # an admin changed the configuration
        await call(c, 'dashboard')
        err, out = await call(c, 'describe_resource', resource='deals')
        assert out['fields']['stage']['enum'] == ['NEW', 'DEMO']
    assert [p for _, p, _, _ in api.calls].count('meta/') == 2


async def test_old_server_falls_back_to_bundled():
    api = FakeApi({'GET meta/': (404, {'detail': 'Not found.'})})
    async with token_client(api) as c:
        err, out = await call(c, 'list_resources')
        assert not err and any(r['resource'] == 'deals' for r in out['results'])
        err, me = await call(c, 'whoami')
    assert me['mcp']['catalog_source'] == 'bundled'


async def test_resource_hidden_by_role_says_so():
    meta = live_meta(7, ['NEW'])
    del meta['resources']['deals']  # what /api/meta/ sends a contributor
    api = VersionedApi({'GET meta/': (200, meta)})
    async with token_client(api) as c:
        err, text = await call(c, 'list_records', resource='deals')
        assert err and 'Your role may not do this (403)' in text
        err, text = await call(c, 'list_records', resource='nonsense')
        assert err and 'Unknown resource' in text
