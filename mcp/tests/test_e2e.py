"""End-to-end: the real server over stdio against a running backend (see README, "Testing").

Needs BIZLOOP_E2E_URL plus a CEO login (BIZLOOP_E2E_CEO=user:password) and a contributor login
(BIZLOOP_E2E_CONTRIBUTOR=user:password) on a throwaway database. Writes records.
"""
import json
import os
import sys
import time
import uuid

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters

URL = os.environ.get('BIZLOOP_E2E_URL')
pytestmark = pytest.mark.skipif(not URL, reason='BIZLOOP_E2E_URL not set')


def server(login: str, **extra) -> Client:
    user, password = login.split(':', 1)
    env = {**os.environ, 'BIZLOOP_URL': URL, 'BIZLOOP_USERNAME': user, 'BIZLOOP_PASSWORD': password,
           'BIZLOOP_DOWNLOAD_DIR': extra.pop('download_dir', '/tmp'), **extra}
    return Client(StdioServerParameters(command=sys.executable, args=['-m', 'bizloop_mcp'], env=env))


async def call(c: Client, tool: str, **args):
    r = await c.call_tool(tool, args)
    text = ''.join(getattr(b, 'text', '') for b in r.content)
    if r.is_error:
        raise AssertionError(f'{tool} failed: {text}')
    if r.structured_content is not None:
        sc = r.structured_content
        return sc.get('result', sc) if isinstance(sc, dict) and set(sc) == {'result'} else sc
    return json.loads(text)


async def error_of(c: Client, tool: str, **args) -> str:
    r = await c.call_tool(tool, args)
    assert r.is_error, f'{tool} should have failed'
    return ''.join(getattr(b, 'text', '') for b in r.content)


async def test_sales_to_delivery_flow(tmp_path):
    tag = uuid.uuid4().hex[:6]
    async with server(os.environ['BIZLOOP_E2E_CEO'], download_dir=str(tmp_path)) as ceo:
        me = await call(ceo, 'whoami')
        assert me['role'] == 'CEO'

        acc = await call(ceo, 'create_record', resource='accounts', data={'name': f'MCP Client {tag}'})
        found = await call(ceo, 'list_records', resource='accounts', search=tag, fields=['name'])
        assert found['results'] == [{'id': acc['id'], 'name': f'MCP Client {tag}'}]

        err = await error_of(ceo, 'create_record', resource='deals', data={'account': acc['id']})
        assert 'title' in err and '400' in err

        deal = await call(ceo, 'create_record', resource='deals',
                          data={'title': f'Website {tag}', 'account': acc['id'], 'value': '150000.00',
                                'branch': 'ENGINEERING'})
        moved = await call(ceo, 'run_action', resource='deals', action='move', id=deal['id'], data={'stage': 'WON'})
        assert moved['stage'] == 'WON'
        projects = await call(ceo, 'list_records', resource='projects', filters={'account': acc['id']})
        assert projects['count'] == 1
        pipeline = await call(ceo, 'run_action', resource='deals', action='pipeline')
        assert any(s['stage'] == 'WON' and s['count'] >= 1 for s in pipeline['results'])

        people = await call(ceo, 'run_action', resource='users', action='mini')
        dev = next(p for p in people['results'] if p.get('username') == os.environ['BIZLOOP_E2E_CONTRIBUTOR'].split(':')[0])
        task = await call(ceo, 'create_record', resource='tasks',
                          data={'title': f'Build homepage {tag}', 'assignee': dev['id'],
                                'project': projects['results'][0]['id'], 'branch': 'ENGINEERING'})

        quote = await call(ceo, 'create_record', resource='quotes', data={
            'account': acc['id'], 'lines': [{'description': 'Website', 'quantity': '1', 'unit_price': '150000'}]})
        pdf = await call(ceo, 'download_file', resource='quotes', action='pdf', id=quote['id'])
        assert pdf['bytes'] > 1000 and open(pdf['path'], 'rb').read(4) == b'%PDF'

        report = await call(ceo, 'finance_report', report='summary')
        assert 'data' in report

        err = await error_of(ceo, 'delete_record', resource='tasks', id=task['id'])
        assert 'Unknown tool' in err or 'not found' in err.lower() or 'delete' in err.lower()

    async with server(os.environ['BIZLOOP_E2E_CONTRIBUTOR']) as dev_c:
        mine = await call(dev_c, 'my_tasks')
        assert task['id'] in [t['id'] for t in mine['results']]
        updated = await call(dev_c, 'update_record', resource='tasks', id=task['id'],
                             data={'status': 'IN_PROGRESS', 'progress': 30})
        assert updated['status'] == 'IN_PROGRESS'
        await call(dev_c, 'run_action', resource='tasks', action='comments', id=task['id'],
                   data={'body': 'Started from the MCP'})
        comments = await call(dev_c, 'run_action', resource='tasks', action='comments', id=task['id'], method='GET')
        assert any(c['body'] == 'Started from the MCP' for c in comments['results'])
        assert '403' in await error_of(dev_c, 'finance_report', report='summary')
        assert '403' in await error_of(dev_c, 'list_records', resource='deals')  # contributors have no sales access


async def test_read_only_mode():
    async with server(os.environ['BIZLOOP_E2E_CEO'], BIZLOOP_READ_ONLY='1') as c:
        names = {t.name for t in (await c.list_tools()).tools}
        assert 'create_record' not in names and 'update_record' not in names and 'run_action' in names
        assert 'read-only' in await error_of(c, 'run_action', resource='notifications', action='read-all')
        assert isinstance(await call(c, 'run_action', resource='tasks', action='board'), dict)


async def test_bad_password_is_reported_without_retries():
    user = os.environ['BIZLOOP_E2E_CEO'].split(':')[0]
    async with server(f'{user}:wrong-password') as c:
        first = await error_of(c, 'whoami')
        second = await error_of(c, 'whoami')
        assert 'Login failed' in first and 'restart' in second


@pytest.mark.skipif(not os.environ.get('BIZLOOP_E2E_SLOW'), reason='needs JWT_ACCESS_MINUTES=1 and 65 s')
async def test_access_token_refresh():
    async with server(os.environ['BIZLOOP_E2E_CEO']) as c:
        await call(c, 'whoami')
        time.sleep(65)
        assert (await call(c, 'whoami'))['role'] == 'CEO'
