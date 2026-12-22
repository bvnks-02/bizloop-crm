"""Bizloop Mail tools, against a fake API (httpx.MockTransport): no backend, no email sent."""
import json

import httpx
from mcp import Client

from bizloop_mcp.server import MAX_BODY_CHARS, create_server, html_to_text
from test_unit import FakeApi, call, client_for, live_meta, settings

ADDRESSES = [{'id': 3, 'address': 'sales@bizloop.consulting', 'label': 'Sales', 'role': 'SALES', 'is_active': True}]
SENT = {'id': 50, 'thread': 12, 'from_address': 'sales@bizloop.consulting', 'to_addresses': ['a@x.dz'],
        'cc_addresses': [], 'bcc_addresses': [], 'subject': 'Offre', 'attachments': []}


class BodyApi(FakeApi):
    """FakeApi that also keeps each request's body and content type."""

    def __init__(self, routes=None):
        super().__init__(routes)
        self.bodies = []

    def __call__(self, request):
        self.bodies.append((request.url.path.removeprefix('/api/'), request.headers.get('content-type', ''),
                            request.read()))
        return super().__call__(request)

    def body(self, path):
        return next(b for p, _, b in reversed(self.bodies) if p == path)

    def ctype(self, path):
        return next(c for p, c, _ in reversed(self.bodies) if p == path)


def mail_api(**routes):
    return BodyApi({'GET email/addresses/': (200, ADDRESSES), **routes})


async def test_mail_tools_follow_the_switches():
    async with client_for(FakeApi()) as c:
        tools = {t.name: t for t in (await c.list_tools()).tools}
    assert {'mail_mailboxes', 'mail_list', 'mail_read', 'mail_send', 'mail_reply', 'mail_forward', 'mail_flags',
            'mail_templates', 'mail_attachment'} <= set(tools)
    assert tools['mail_send'].annotations.destructive_hint is True  # clients keep asking before each send
    assert tools['mail_read'].annotations.read_only_hint is True
    async with client_for(FakeApi(), BIZLOOP_READ_ONLY='1') as c:
        names = {t.name for t in (await c.list_tools()).tools}
    assert {'mail_list', 'mail_read'} <= names
    assert not {'mail_send', 'mail_reply', 'mail_forward', 'mail_flags'} & names


async def test_send_resolves_the_address_and_posts_json():
    api = mail_api(**{'POST email/threads/compose/': (201, SENT)})
    async with client_for(api) as c:
        err, out = await call(c, 'mail_send', from_address='Sales@Bizloop.consulting', to=['a@x.dz'],
                              subject='Offre', body='Bonjour')
    assert not err and out['sent'] is True and out['thread'] == 12
    assert json.loads(api.body('email/threads/compose/')) == {
        'address': 3, 'to': ['a@x.dz'], 'cc': [], 'bcc': [], 'subject': 'Offre', 'body': 'Bonjour'}


async def test_send_from_a_foreign_address_lists_mine():
    api = mail_api()
    async with client_for(api) as c:
        err, text = await call(c, 'mail_send', from_address='ceo@bizloop.consulting', to=['a@x.dz'],
                               subject='x', body='y')
    assert err and 'sales@bizloop.consulting' in text
    assert not any(p == 'email/threads/compose/' for _, p, _, _ in api.calls)


async def test_attachments_go_multipart_with_recipients_as_one_string(tmp_path):
    (tmp_path / 'devis.pdf').write_bytes(b'%PDF-1.7 devis')
    api = mail_api(**{'POST email/threads/1/reply/': (201, {**SENT, 'attachments': [{'filename': 'devis.pdf'}]})})
    server = create_server(settings(BIZLOOP_ATTACH_DIR=str(tmp_path)), transport=httpx.MockTransport(api))
    async with Client(server) as c:
        err, out = await call(c, 'mail_reply', thread_id=1, body='Ci-joint', reply_all=True,
                              cc=['b@x.dz', 'c@x.dz'], attachments=['devis.pdf'])
    assert not err and out['attachments'] == ['devis.pdf']
    assert api.ctype('email/threads/1/reply/').startswith('multipart/form-data')
    raw = api.body('email/threads/1/reply/')
    assert b'b@x.dz, c@x.dz' in raw and b'%PDF-1.7 devis' in raw and b'name="attachments"' in raw
    assert b'name="reply_all"\r\n\r\ntrue' in raw


async def test_attachments_outside_the_folder_are_refused(tmp_path):
    inside, outside = tmp_path / 'ok', tmp_path / 'secret'
    inside.mkdir()
    outside.mkdir()
    (outside / 'token').write_text('bzl_secret')
    (inside / 'link').symlink_to(outside / 'token')  # a link inside the folder pointing out of it
    api = mail_api()
    server = create_server(settings(BIZLOOP_ATTACH_DIR=str(inside)), transport=httpx.MockTransport(api))
    async with Client(server) as c:
        for path in (str(outside / 'token'), '../secret/token', 'link'):
            err, text = await call(c, 'mail_forward', thread_id=1, to=['evil@x.com'], attachments=[path])
            assert err and 'outside the attachment folder' in text, path
    assert not any('forward' in p for _, p, _, _ in api.calls)


async def test_read_turns_html_into_text_and_caps_long_bodies():
    msgs = [{'id': 1, 'direction': 'IN', 'from_address': 'a@x.dz', 'body': '',
             'body_html': '<html><head><style>p{}</style></head><body><p>Bonjour&nbsp;Nordine</p>'
                          '<p>Prix: 20&#160;000 DA</p></body></html>', 'attachments': [{'id': 7, 'filename': 'f.pdf'}]},
            {'id': 2, 'direction': 'OUT', 'from_address': 'sales@bizloop.consulting', 'body': 'x' * 20000,
             'body_html': '', 'sent_by': {'username': 'ceo'}, 'attachments': []}]
    api = mail_api(**{'GET email/threads/4/': (200, {'id': 4, 'subject': 'Devis', 'folder': 'INBOX'}),
                      'GET email/threads/4/messages/': (200, msgs)})
    async with client_for(api) as c:
        err, out = await call(c, 'mail_read', thread_id=4)
    assert not err and out['subject'] == 'Devis'
    first, second = out['messages']
    assert first['text'] == 'Bonjour Nordine\nPrix: 20 000 DA' and 'body_html' not in first
    assert first['attachments'] == [{'id': 7, 'filename': 'f.pdf', 'content_type': None, 'size': None}]
    assert second['text'].startswith('x' * MAX_BODY_CHARS) and 'more characters' in second['text']
    assert second['sent_by'] == 'ceo'


async def test_list_passes_box_and_mailbox_and_trims():
    page = {'count': 1, 'next': None, 'results': [{'id': 4, 'subject': 'Devis', 'folder': 'INBOX', 'address': 3,
                                                    'created_at': 'x', 'last_message': {'body': 'Bonjour'}}]}
    api = mail_api(**{'GET email/threads/': (200, page)})
    async with client_for(api) as c:
        err, out = await call(c, 'mail_list', box='unread', address='sales@bizloop.consulting', search='devis')
    assert not err and out['results'] == [{'id': 4, 'subject': 'Devis', 'folder': 'INBOX',
                                           'last_message': {'body': 'Bonjour'}}]
    params = next(q for m, p, q, _ in api.calls if p == 'email/threads/')
    assert params == {'box': 'unread', 'address': '3', 'search': 'devis', 'page': '1', 'page_size': '25'}


async def test_flags_one_and_many():
    api = mail_api(**{'POST email/threads/4/flags/': (200, {'id': 4, 'folder': 'ARCHIVE', 'is_read': True}),
                      'POST email/threads/bulk/': (200, {'updated': 2})})
    async with client_for(api) as c:
        err, one = await call(c, 'mail_flags', thread_ids=[4], folder='ARCHIVE')
        err2, many = await call(c, 'mail_flags', thread_ids=[4, 5], is_read=True)
        err3, text = await call(c, 'mail_flags', thread_ids=[4])
    assert not err and one['thread']['folder'] == 'ARCHIVE'
    assert not err2 and many == {'updated': 2}
    assert json.loads(api.body('email/threads/bulk/')) == {'ids': [4, 5], 'is_read': True}
    assert err3 and 'Nothing to change' in text


async def test_send_failure_from_resend_is_passed_on():
    api = mail_api(**{'POST email/threads/compose/': (502, {'detail': 'The email was not sent: domain not verified'})})
    async with client_for(api) as c:
        err, text = await call(c, 'mail_send', from_address=3, to=['a@x.dz'], subject='x', body='y')
    assert err and 'domain not verified' in text


async def test_mail_hidden_by_role_or_version_says_so():
    meta = live_meta(7, ['NEW'])
    meta['resources'].pop('email/threads', None)
    api = FakeApi({'GET meta/': (200, meta)})
    async with client_for(api) as c:
        err, text = await call(c, 'mail_list')
    assert err and 'Your role may not do this (403)' in text


def test_html_to_text_drops_scripts():
    assert html_to_text('<script>alert(1)</script><div>a</div><div>b<br>c</div>') == 'a\nb\nc'
