"""Overdue invoices have one definition, shown in the API, the filter, the default order and the summary."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from core.models import Role
from crmapp.models import Account
from finance import services
from sales.models import Invoice

from .base import BizloopTestCase


class OverdueTests(BizloopTestCase):
    def make(self, acc, due_in_days, issue=True):
        self.as_(Role.SALES)
        inv = self.client.post('/api/invoices/', {'account': acc.pk, 'tax_rate': '0', 'lines': [
            {'description': 'Work', 'quantity': '1', 'unit_price': '1000.00'}]}, format='json').data
        if issue:
            self.client.post(f"/api/invoices/{inv['id']}/issue/")
            Invoice.objects.filter(pk=inv['id']).update(due_date=timezone.localdate() + timedelta(days=due_in_days))
        return inv['id']

    def test_overdue_flag_filter_order_and_summary(self):
        acc = Account.objects.create(name='Client')
        on_time = self.make(acc, 10)
        late_12 = self.make(acc, -12)
        late_30 = self.make(acc, -30)
        draft = self.make(acc, 0, issue=False)
        rows = self.client.get('/api/invoices/').data['results']
        ids = [r['id'] for r in rows]
        self.assertEqual(ids[:2], [late_30, late_12])  # most overdue first, then the usual order
        self.assertEqual({r['id']: r['days_overdue'] for r in rows},
                         {late_30: 30, late_12: 12, on_time: 0, draft: 0})
        only = self.client.get('/api/invoices/?overdue=1').data['results']
        self.assertEqual(sorted(r['id'] for r in only), sorted([late_12, late_30]))
        self.assertEqual(services.summary()['receivable_overdue'], Decimal('2000.00'))
        self.assertEqual(services.summary()['receivable'], Decimal('3000.00'))

    def test_paid_invoice_is_not_overdue(self):
        acc = Account.objects.create(name='Client')
        inv = self.make(acc, -5)
        from finance.models import MoneyAccount
        bank = MoneyAccount.objects.create(name='B', kind='BANK')
        r = self.client.post('/api/payments/', {'invoice': inv, 'amount': '1000.00', 'money_account': bank.pk,
                                                'date': str(timezone.localdate())}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.client.get(f'/api/invoices/{inv}/').data['days_overdue'], 0)
        self.assertEqual(self.client.get('/api/invoices/?overdue=1').data['results'], [])


    def test_account_page_money_for_finance_roles_only(self):
        acc = Account.objects.create(name='Client')
        self.make(acc, 10)                 # open, on time: 1000
        self.make(acc, -12)                # open, late: 1000
        self.make(acc, 0, issue=False)     # draft: not counted
        self.as_(Role.SALES)
        b = self.client.get(f'/api/accounts/{acc.pk}/').data['billing']
        self.assertEqual((Decimal(b['invoiced']), Decimal(b['outstanding']), Decimal(b['overdue']), Decimal(b['paid'])),
                         (Decimal('2000'), Decimal('2000'), Decimal('1000'), Decimal('0')))
        self.assertIsNone(self.client.get('/api/accounts/').data['results'][0]['billing'])  # lists stay cheap
        self.as_(Role.CTO)
        self.assertNotIn('billing', self.client.get(f'/api/accounts/{acc.pk}/').data)
