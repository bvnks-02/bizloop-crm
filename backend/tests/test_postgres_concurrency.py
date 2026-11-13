"""Concurrency checks that only mean something on PostgreSQL (row locks are no-ops on SQLite). Audit B4-03, B9-04."""
import threading
import unittest
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient, APITransactionTestCase

from core.models import Profile, Role
from crmapp.models import Account
from finance.models import MoneyAccount, Transaction
from sales.models import Invoice, InvoiceLine

User = get_user_model()


@unittest.skipUnless(settings.IS_POSTGRES, 'needs PostgreSQL row locks')
class ConcurrentPaymentTests(APITransactionTestCase):
    def setUp(self):
        call_command('bootstrap', verbosity=0)
        self.user = User.objects.create_user(username='sales', password='x')
        Profile.objects.filter(user=self.user).update(role=Role.SALES)
        self.cash = MoneyAccount.objects.get(name='Cash box')
        acc = Account.objects.create(name='Client')
        self.invoice = Invoice.objects.create(account=acc, status=Invoice.Status.ISSUED)
        InvoiceLine.objects.create(invoice=self.invoice, description='x', quantity=1, unit_price=Decimal('20000'))
        self.invoice.recalculate()

    def _pay(self, results, barrier):
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=self.user.pk))
        barrier.wait()
        try:
            r = client.post('/api/payments/', {'invoice': self.invoice.pk, 'amount': '15000.00',
                                               'money_account': self.cash.pk})
            results.append(r.status_code)
        finally:
            connection.close()

    def test_double_tap_cannot_overpay(self):
        results, barrier = [], threading.Barrier(2)
        threads = [threading.Thread(target=self._pay, args=(results, barrier)) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [201, 400])
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('15000.00'))
        self.assertEqual(Transaction.objects.filter(payment__invoice=self.invoice).count(), 1)
