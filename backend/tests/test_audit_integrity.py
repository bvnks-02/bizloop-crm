"""Phase 0.6: the audit log records role changes and never stores secrets (audit B2-01, B2-02, B2-12)."""
from core.models import AuditLog, Role

from .base import BizloopTestCase


class AuditIntegrityTests(BizloopTestCase):
    def user_rows(self, user, action='update'):
        return AuditLog.objects.filter(model='auth.user', object_id=str(user.pk), action=action)

    def test_role_change_writes_one_row_with_before_and_after(self):
        target = self.users[Role.CONTRIBUTOR]
        self.as_(Role.CEO)
        r = self.client.patch(f'/api/users/{target.pk}/', {'profile': {'role': 'SALES', 'branch': 'GENERAL',
                                                                       'default_commission_rate': '10.00'}},
                              format='json')
        self.assertEqual(r.status_code, 200, r.data)
        rows = self.user_rows(target)
        self.assertEqual(rows.count(), 1)
        changes = rows.get().changes
        self.assertEqual(changes['profile.role'], ['CONTRIBUTOR', 'SALES'])
        self.assertEqual(changes['profile.branch'], ['ENGINEERING', 'GENERAL'])
        self.assertEqual(changes['profile.default_commission_rate'], ['0.00', '10.00'])

    def test_no_password_hash_in_audit_on_create_or_reset(self):
        self.as_(Role.CEO)
        r = self.client.post('/api/users/', {'username': 'newbie', 'password': 'a-long-password-1',
                                             'profile': {'role': 'CONTRIBUTOR'}}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.patch(f'/api/users/{r.data["id"]}/', {'password': 'another-long-pass-2'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        dump = str(list(AuditLog.objects.values_list('changes', flat=True)))
        self.assertNotIn('pbkdf2', dump)
        self.assertNotIn('telegram_link_code', dump)
        reset = AuditLog.objects.filter(model='auth.user', action='update').latest('id')
        self.assertEqual(reset.changes.get('password'), 'changed')

    def test_self_edit_and_password_change_are_audited(self):
        me = self.as_(Role.SALES)
        r = self.client.patch('/api/auth/me/', {'email': 'sales@example.com'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.user_rows(me).get().changes['email'], ['', 'sales@example.com'])
        me.set_password('x-old-password-1')
        me.save()
        r = self.client.post('/api/auth/change-password/', {'current_password': 'x-old-password-1',
                                                            'new_password': 'a-brand-new-pass-9'})
        self.assertEqual(r.status_code, 200, getattr(r, 'data', None))  # fresh tokens since 1.9
        self.assertIn('access', r.data)
        self.assertTrue(self.user_rows(me).filter(changes__password='changed').exists())

    def test_quote_sent_moves_deal_with_an_audit_row(self):
        from crmapp.models import Account
        from sales.models import Deal
        self.as_(Role.SALES)
        acc = Account.objects.create(name='A')
        deal = Deal.objects.create(title='D', account=acc, owner=self.users[Role.SALES], stage='BRIEF')
        r = self.client.post('/api/quotes/', {'account': acc.pk, 'deal': deal.pk, 'status': 'SENT', 'lines': [
            {'description': 'x', 'quantity': '1', 'unit_price': '10.00'}]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        deal.refresh_from_db()
        self.assertEqual(deal.stage, 'QUOTE_SENT')
        row = AuditLog.objects.filter(model='sales.deal', object_id=str(deal.pk)).latest('id')
        self.assertEqual(row.changes['stage'], ['BRIEF', 'QUOTE_SENT'])


class AuditPurgeMigrationTests(BizloopTestCase):
    def test_purge_removes_secrets_from_old_rows(self):
        from importlib import import_module
        from django.apps import apps
        mod = import_module('core.migrations.0002_purge_audit_secrets')
        row = AuditLog.objects.create(action='create', model='auth.user', object_id='1',
                                      changes={'password': 'pbkdf2_sha256$x', 'username': 'a'})
        row2 = AuditLog.objects.create(action='update', model='auth.user', object_id='1',
                                       changes={'password': ['pbkdf2_sha256$a', 'pbkdf2_sha256$b']})
        mod.purge(apps, None)
        row.refresh_from_db()
        row2.refresh_from_db()
        self.assertEqual(row.changes, {'password': 'changed', 'username': 'a'})
        self.assertEqual(row2.changes, {'password': 'changed'})
