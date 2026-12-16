"""Personal access tokens (spec 003 §6 Phase 0b)."""
from datetime import timedelta
from unittest import mock

from django.forms.models import model_to_dict
from django.utils import timezone

from core.models import PersonalAccessToken, Profile, Role

from .base import BizloopTestCase


class TokenAuthTests(BizloopTestCase):
    def setUp(self):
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
