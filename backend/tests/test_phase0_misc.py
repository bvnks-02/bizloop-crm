"""Smaller Phase 0 items: B5-06, B2-09, B3-06."""
from decimal import Decimal

from core.models import Role
from crmapp.models import Account, Activity, Contact
from delivery.models import Project
from finance.models import MoneyAccount, Transaction
from sales.models import Invoice, InvoiceLine

from .base import BizloopTestCase


class AutoEntryLockTests(BizloopTestCase):
    def test_payment_income_cannot_move_to_another_project(self):
        cash = MoneyAccount.objects.get(name='Cash box')
        p1 = Project.objects.create(name='P1', owner=self.users[Role.COO])
        p2 = Project.objects.create(name='P2', owner=self.users[Role.COO])
        inv = Invoice.objects.create(account=Account.objects.create(name='A'), project=p1, status='ISSUED')
        InvoiceLine.objects.create(invoice=inv, description='x', unit_price=Decimal('100'))
        inv.recalculate()
        self.as_(Role.SALES)
        r = self.client.post('/api/payments/', {'invoice': inv.pk, 'amount': '100.00', 'money_account': cash.pk})
        self.assertEqual(r.status_code, 201, r.data)
        tx = Transaction.objects.get(payment_id=r.data['id'])
        for field, value in [('project', p2.pk), ('branch', 'MEDIA'), ('campaign', None), ('category', None)]:
            r = self.client.patch(f'/api/finance/transactions/{tx.pk}/', {field: value}, format='json')
            if field in ('campaign',) and r.status_code == 200:
                continue  # unchanged value is accepted
            self.assertEqual(r.status_code, 400, field)
        tx.refresh_from_db()
        self.assertEqual(tx.project, p1)
        r = self.client.patch(f'/api/finance/transactions/{tx.pk}/', {'description': 'better text'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)


class UniqueEmailTests(BizloopTestCase):
    def test_email_is_unique_case_insensitive(self):
        ceo = self.users[Role.CEO]
        ceo.email = 'boss@bizloop.dz'
        ceo.save()
        self.as_(Role.SALES)
        r = self.client.patch('/api/auth/me/', {'email': 'BOSS@bizloop.dz'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.as_(Role.CEO)
        r = self.client.post('/api/users/', {'username': 'n', 'password': 'a-long-password-1', 'email': 'Boss@Bizloop.dz',
                                             'profile': {'role': 'CONTRIBUTOR'}}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_ambiguous_email_does_not_log_in_as_someone_else(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        a = User.objects.create_user(username='a1', password='pass-one-1234', email='same@x.dz')
        User.objects.create_user(username='a2', password='pass-two-1234', email='same@x.dz')
        self.client.force_authenticate(None)
        r = self.client.post('/api/auth/login/', {'username': 'same@x.dz', 'password': 'pass-two-1234'})
        self.assertEqual(r.status_code, 401)
        r = self.client.post('/api/auth/login/', {'username': 'a1', 'password': 'pass-one-1234'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(a.pk)


class AccountDeleteTests(BizloopTestCase):
    def test_account_with_history_cannot_be_deleted(self):
        acc = Account.objects.create(name='A')
        Contact.objects.create(first_name='C', account=acc)
        self.as_(Role.CEO)
        self.assertEqual(self.client.delete(f'/api/accounts/{acc.pk}/').status_code, 400)
        acc2 = Account.objects.create(name='B')
        Activity.objects.create(title='x', account=acc2)
        self.assertEqual(self.client.delete(f'/api/accounts/{acc2.pk}/').status_code, 400)
        empty = Account.objects.create(name='C')
        self.assertEqual(self.client.delete(f'/api/accounts/{empty.pk}/').status_code, 204)
