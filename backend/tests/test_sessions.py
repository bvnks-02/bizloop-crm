"""Phase 1.9: sessions end server-side, first passwords are replaced, sign-ins are audited and rate-limited
(B1-03, B1-04, B1-10, B2-04, B2-11)."""
from io import StringIO

from django.core.management import call_command
from django.core.cache import cache
from rest_framework.test import APIClient

from core.models import AuditLog, Profile, Role

from .base import BizloopTestCase, User

PASSWORD = 'Correct-horse-42'


class SessionTests(BizloopTestCase):
    def setUp(self):
        cache.clear()  # the login throttle counts in the shared cache; DRF reads its rates at import time
        self.user = self.users[Role.SALES]
        self.user.set_password(PASSWORD)
        self.user.save()

    def login(self, username='sales', password=PASSWORD, ip='203.0.113.7', xff=None):
        c = APIClient(REMOTE_ADDR=ip)
        headers = {'HTTP_X_FORWARDED_FOR': xff} if xff else {}
        return c.post('/api/auth/login/', {'username': username, 'password': password}, **headers)

    def bearer(self, access):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        return c

    def test_old_refresh_token_refused_after_logout(self):
        tokens = self.login().data
        c = self.bearer(tokens['access'])
        self.assertEqual(c.post('/api/auth/logout/', {'refresh': tokens['refresh']}).status_code, 204)
        r = APIClient().post('/api/auth/refresh/', {'refresh': tokens['refresh']})
        self.assertEqual(r.status_code, 401)

    def test_rotated_refresh_token_is_blacklisted(self):
        tokens = self.login().data
        first = APIClient().post('/api/auth/refresh/', {'refresh': tokens['refresh']})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(APIClient().post('/api/auth/refresh/', {'refresh': tokens['refresh']}).status_code, 401)

    def test_password_change_ends_other_sessions_and_keeps_this_one(self):
        other = self.login().data  # another device
        this = self.login().data
        r = self.bearer(this['access']).post('/api/auth/change-password/', {
            'current_password': PASSWORD, 'new_password': 'Another-strong-77'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.bearer(other['access']).get('/api/auth/me/').status_code, 401)
        self.assertEqual(self.bearer(this['access']).get('/api/auth/me/').status_code, 401)
        self.assertEqual(APIClient().post('/api/auth/refresh/', {'refresh': other['refresh']}).status_code, 401)
        self.assertEqual(self.bearer(r.data['access']).get('/api/auth/me/').status_code, 200)
        self.assertEqual(APIClient().post('/api/auth/refresh/', {'refresh': r.data['refresh']}).status_code, 200)

    def test_sign_out_everywhere(self):
        a, b = self.login().data, self.login().data
        self.assertEqual(self.bearer(a['access']).post('/api/auth/logout/', {'everywhere': True}).status_code, 204)
        self.assertEqual(self.bearer(b['access']).get('/api/auth/me/').status_code, 401)
        self.assertEqual(self.bearer(self.login().data['access']).get('/api/auth/me/').status_code, 200)

    def test_deactivation_ends_sessions(self):
        tokens = self.login().data
        self.as_(Role.CEO)
        self.assertEqual(self.client.delete(f'/api/users/{self.user.pk}/').status_code, 204)
        self.assertEqual(APIClient().post('/api/auth/refresh/', {'refresh': tokens['refresh']}).status_code, 401)

    def test_new_account_must_change_first_password(self):
        self.as_(Role.CEO)
        r = self.client.post('/api/users/', {'username': 'newbie', 'first_name': 'New', 'password': PASSWORD,
                                             'profile': {'role': 'CONTRIBUTOR'}}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        login = self.login('newbie')
        self.assertTrue(login.data['must_change_password'])
        c = self.bearer(login.data['access'])
        self.assertEqual(c.get('/api/tasks/').status_code, 403)
        me = c.get('/api/auth/me/')
        self.assertEqual((me.status_code, me.data['profile']['must_change_password']), (200, True))
        r = c.post('/api/auth/change-password/', {'current_password': PASSWORD, 'new_password': 'Mine-only-2026'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.bearer(r.data['access']).get('/api/tasks/').status_code, 200)

    def test_ceo_reset_forces_change_and_ends_sessions(self):
        tokens = self.login().data
        self.as_(Role.CEO)
        r = self.client.patch(f'/api/users/{self.user.pk}/', {'password': 'Temp-pass-9911'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.bearer(tokens['access']).get('/api/auth/me/').status_code, 401)
        self.assertTrue(Profile.objects.get(user=self.user).must_change_password)

    def test_logins_are_audited_and_username_lockout(self):
        self.assertEqual(self.login().status_code, 200)
        ok = AuditLog.objects.get(action='login', changes__result='ok')
        self.assertEqual((ok.actor_id, ok.changes['ip']), (self.user.pk, '203.0.113.7'))
        for _ in range(5):
            self.assertEqual(self.login(password='wrong', ip=f'198.51.100.{_}').status_code, 401)
        # Locked even with the right password and from a new address.
        self.assertEqual(self.login(ip='192.0.2.1').status_code, 429)
        self.assertEqual(AuditLog.objects.filter(action='login', changes__result='failed').count(), 5)
        call_command('reset_login', 'sales', stdout=StringIO())
        self.assertTrue(Profile.objects.get(user=self.user).must_change_password)

    def test_forged_forwarded_for_does_not_change_throttle_identity(self):
        # The client sends a forged header; nginx (REMOTE_ADDR) appends the address it saw, and with one proxy
        # the API trusts only that last entry.
        self.login(password='wrong', ip='172.18.0.5', xff='1.1.1.1, 203.0.113.7')
        row = AuditLog.objects.get(action='login', changes__result='failed')
        self.assertEqual(row.changes['ip'], '203.0.113.7')

    def test_bootstrap_ceo_must_change_password(self):
        with self.settings():
            import os
            os.environ.update(BIZLOOP_CEO_USERNAME='boss', BIZLOOP_CEO_PASSWORD='Boot-pass-123')
            try:
                call_command('bootstrap', verbosity=0)
            finally:
                os.environ.pop('BIZLOOP_CEO_USERNAME'), os.environ.pop('BIZLOOP_CEO_PASSWORD')
        self.assertTrue(User.objects.get(username='boss').profile.must_change_password)
