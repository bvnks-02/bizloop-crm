"""Personal access tokens (spec 003 §6 Phase 0b)."""
from datetime import timedelta
from unittest import mock

from django.forms.models import model_to_dict
from django.utils import timezone

from core.models import PersonalAccessToken, Profile, Role

from .base import BizloopTestCase


class TokenAuthTests(BizloopTestCase):
    def setUp(self):
        super().setUp()
        self.sales = self.users[Role.SALES]
        self.row, self.token = PersonalAccessToken.issue(self.sales, 'mcp', 'write')

    def get(self, url, token=None):
        return self.client.get(url, HTTP_AUTHORIZATION=f'Bearer {token or self.token}')

    def test_valid_write_token_authenticates(self):
        r = self.get('/api/auth/me/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['username'], 'sales')

    def test_read_token_refused_on_write(self):
        _, token = PersonalAccessToken.issue(self.sales, 'ro', 'read')
        r = self.client.post('/api/accounts/', {'name': 'X'}, format='json', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.get('/api/accounts/', token).status_code, 200)

    def test_revoked_token_401(self):
        PersonalAccessToken.objects.filter(pk=self.row.pk).update(revoked_at=timezone.now())
        self.assertEqual(self.get('/api/auth/me/').status_code, 401)

    def test_expired_token_401(self):
        PersonalAccessToken.objects.filter(pk=self.row.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.get('/api/auth/me/').status_code, 401)

    def test_unknown_token_401(self):
        self.assertEqual(self.get('/api/auth/me/', 'bzl_nope').status_code, 401)

    def test_inactive_user_token_401(self):
        type(self.sales).objects.filter(pk=self.sales.pk).update(is_active=False)
        self.assertEqual(self.get('/api/auth/me/').status_code, 401)

    def test_must_change_password_applies(self):
        Profile.objects.filter(user=self.sales).update(must_change_password=True)
        self.assertEqual(self.get('/api/accounts/').status_code, 403)
        self.assertEqual(self.get('/api/auth/me/').status_code, 200)

    def test_token_stored_hashed(self):
        self.assertNotEqual(self.row.token_hash, self.token)
        self.assertEqual(self.row.token_hash, PersonalAccessToken.hash(self.token))
        self.assertNotIn(self.token, str(model_to_dict(self.row)))
        self.assertTrue(self.token.startswith('bzl_'))
        self.assertEqual(self.row.prefix, self.token[:12])
        self.assertAlmostEqual(self.row.expires_at, timezone.now() + timedelta(days=90), delta=timedelta(minutes=1))

    def test_last_used_written_once_per_minute(self):
        t0 = timezone.now()
        with mock.patch('django.utils.timezone.now', return_value=t0):
            self.get('/api/auth/me/')
        self.row.refresh_from_db()
        self.assertEqual(self.row.last_used_at, t0)
        with mock.patch('django.utils.timezone.now', return_value=t0 + timedelta(seconds=30)):
            self.get('/api/auth/me/')
        self.row.refresh_from_db()
        self.assertEqual(self.row.last_used_at, t0)
        with mock.patch('django.utils.timezone.now', return_value=t0 + timedelta(seconds=61)):
            self.get('/api/auth/me/')
        self.row.refresh_from_db()
        self.assertEqual(self.row.last_used_at, t0 + timedelta(seconds=61))

    def test_jwt_still_works(self):
        r = self.client.post('/api/auth/login/', {'username': 'sales', 'password': 'x'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.get('/api/auth/me/', r.data['access']).status_code, 200)

    def test_expired_or_garbage_jwt_is_401_not_403(self):
        r = self.get('/api/accounts/', 'garbage')
        self.assertEqual(r.status_code, 401)
        self.assertIn('WWW-Authenticate', r.headers)
        self.assertEqual(self.client.get('/api/accounts/').status_code, 401)

    def test_sign_out_everywhere_revokes_tokens(self):
        self.as_(self.sales)
        self.assertEqual(self.client.post('/api/auth/logout/', {'everywhere': True}, format='json').status_code, 204)
        self.client.force_authenticate(None)
        self.assertEqual(self.get('/api/auth/me/').status_code, 401)

    def test_password_change_revokes_tokens(self):
        self.as_(self.sales)
        r = self.client.post('/api/auth/change-password/',
                             {'current_password': 'x', 'new_password': 'A-much-better-pass-2026'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.client.force_authenticate(None)
        self.assertEqual(self.get('/api/auth/me/').status_code, 401)


class TokenApiTests(BizloopTestCase):
    URL = '/api/auth/tokens/'

    def test_create_returns_token_once(self):
        self.as_(Role.SALES)
        r = self.client.post(self.URL, {'name': 'mcp', 'scope': 'read'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data['token'].startswith('bzl_'))
        self.assertEqual(r.data['scope'], 'read')
        items = self.client.get(self.URL).data
        items = items.get('results', items) if isinstance(items, dict) else items
        self.assertEqual(len(items), 1)
        self.assertNotIn('token', items[0])
        self.assertNotIn('token_hash', items[0])

    def test_create_without_expiry(self):
        self.as_(Role.SALES)
        r = self.client.post(self.URL, {'name': 'forever', 'days': None}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIsNone(r.data['expires_at'])

    def _list(self):
        data = self.client.get(self.URL).data
        return data.get('results', data) if isinstance(data, dict) else data

    def test_list_only_own_tokens(self):
        PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        PersonalAccessToken.issue(self.users[Role.CONTRIBUTOR], 'b')
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual([t['name'] for t in self._list()], ['b'])
        self.as_(Role.CEO)
        self.assertEqual(sorted(t['name'] for t in self._list()), ['a', 'b'])

    def test_revoke_own(self):
        row, _ = PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        self.as_(Role.SALES)
        self.assertEqual(self.client.post(f'{self.URL}{row.pk}/revoke/').status_code, 200)
        row.refresh_from_db()
        self.assertIsNotNone(row.revoked_at)

    def test_cannot_revoke_others_token(self):
        row, _ = PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.post(f'{self.URL}{row.pk}/revoke/').status_code, 404)

    def test_ceo_can_revoke_any(self):
        row, _ = PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        self.as_(Role.CEO)
        self.assertEqual(self.client.post(f'{self.URL}{row.pk}/revoke/').status_code, 200)

    def test_no_edit_or_delete(self):
        row, _ = PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        self.as_(Role.SALES)
        # No detail route exists (list/create/revoke only), so edits and deletes never reach a view.
        self.assertIn(self.client.patch(f'{self.URL}{row.pk}/', {'name': 'x'}, format='json').status_code, (404, 405))
        self.assertIn(self.client.delete(f'{self.URL}{row.pk}/').status_code, (404, 405))
        row.refresh_from_db()
        self.assertEqual(row.name, 'a')

    def test_token_cannot_create_tokens(self):
        _, token = PersonalAccessToken.issue(self.users[Role.SALES], 'a')
        r = self.client.post(self.URL, {'name': 'b'}, format='json', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(r.status_code, 403)

    def test_create_and_revoke_audited(self):
        from core.models import AuditLog
        self.as_(Role.SALES)
        pk = self.client.post(self.URL, {'name': 'mcp'}, format='json').data['id']
        self.client.post(f'{self.URL}{pk}/revoke/')
        logs = AuditLog.objects.filter(model='core.personalaccesstoken', object_id=str(pk)).order_by('id')
        self.assertEqual([lg.action for lg in logs], [AuditLog.Action.CREATE, AuditLog.Action.UPDATE])
        self.assertNotIn('token_hash', logs[0].changes)

    def test_unauthenticated_refused(self):
        self.assertEqual(self.client.get(self.URL).status_code, 401)
