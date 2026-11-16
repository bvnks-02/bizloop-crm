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


@unittest.skipUnless(settings.IS_POSTGRES, 'needs PostgreSQL row locks')
class ConcurrentIssueTests(APITransactionTestCase):
    """Two invoices issued at the same moment get consecutive, distinct numbers (audit B4-05)."""

    def setUp(self):
        call_command('bootstrap', verbosity=0)
        self.user = User.objects.create_user(username='sales', password='x')
        Profile.objects.filter(user=self.user).update(role=Role.SALES)
        acc = Account.objects.create(name='Client')
        self.drafts = []
        for _ in range(4):
            inv = Invoice.objects.create(account=acc)
            InvoiceLine.objects.create(invoice=inv, description='x', quantity=1, unit_price=Decimal('100'))
            inv.recalculate()
            self.drafts.append(inv.pk)

    def _issue(self, pk, results, barrier):
        client = APIClient()
        client.force_authenticate(User.objects.get(pk=self.user.pk))
        barrier.wait()
        try:
            r = client.post(f'/api/invoices/{pk}/issue/')
            results.append((r.status_code, r.data.get('number')))
        finally:
            connection.close()

    def test_parallel_issues_get_consecutive_numbers(self):
        results, barrier = [], threading.Barrier(len(self.drafts))
        threads = [threading.Thread(target=self._issue, args=(pk, results, barrier)) for pk in self.drafts]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual({code for code, _ in results}, {200})
        seqs = sorted(int(n.rsplit('-', 1)[1]) for _, n in results)
        self.assertEqual(seqs, [1, 2, 3, 4])
