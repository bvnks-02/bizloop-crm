"""Audit 0.9: the read-only data check finds each kind of broken record and changes nothing."""
import json
from decimal import Decimal
from io import StringIO

from django.core.management import call_command

from core.models import Role
from crmapp.models import Account
from delivery.models import Project
from finance.models import Commission, MoneyAccount, Transaction
from sales.models import Invoice, InvoiceLine, Payment, Quote

from .base import BizloopTestCase


def run_check():
    out = StringIO()
    try:
        call_command('data_check', '--json', stdout=out)
        code = 0
    except SystemExit as e:
        code = e.code
    return code, json.loads(out.getvalue())


class DataCheckTests(BizloopTestCase):
    def test_clean_database_reports_nothing(self):
        code, data = run_check()
        self.assertEqual(code, 0)
        self.assertEqual(data['findings'], {})

    def test_finds_broken_records_without_changing_them(self):
        acc = Account.objects.create(name='Client')
        cash = MoneyAccount.objects.get(name='Cash box')
        inv = Invoice.objects.create(account=acc, status='ISSUED')
        InvoiceLine.objects.create(invoice=inv, description='x', unit_price=Decimal('100'))
        inv.recalculate()
        Invoice.objects.filter(pk=inv.pk).update(total=Decimal('50'))           # total edited away from lines
        Payment.objects.create(invoice=inv, amount=Decimal('80'), money_account=cash)  # no transaction, overpaid
        void = Invoice.objects.create(account=acc, status='VOID')
        Payment.objects.create(invoice=void, amount=Decimal('10'), money_account=cash)
        q = Quote.objects.create(account=acc, status='ACCEPTED')
        Invoice.objects.create(account=acc, quote=q, status='DRAFT')
        Invoice.objects.create(account=acc, quote=q, status='DRAFT')
        Invoice.objects.filter(number__endswith='-0003').delete()                # hole in the series
        project = Project.objects.create(name='P', owner=self.users[Role.COO])
        Commission.objects.create(project=project, contributor=self.users[Role.SALES], status='PAID',
                                  basis='FIXED', fixed_amount=Decimal('5'))
        before = list(Invoice.objects.values_list('id', 'total', 'amount_paid', 'status').order_by('id'))

        code, data = run_check()
        self.assertEqual(code, 3)
        found = set(data['findings'])
        for check in ['invoice_total_differs_from_lines', 'paid_more_than_total', 'void_with_live_payments',
                      'payment_without_transaction', 'amount_paid_differs_from_payments',
                      'commission_paid_without_approval', 'commission_paid_without_transaction',
                      'invoice_number_holes']:
            self.assertIn(check, found)
        # The quote's second invoice was deleted to make the hole, so add a fresh pair for this check.
        Invoice.objects.create(account=acc, quote=q, status='ISSUED')
        self.assertIn('quote_with_several_invoices', run_check()[1]['findings'])
        after = list(Invoice.objects.values_list('id', 'total', 'amount_paid', 'status').order_by('id'))
        self.assertEqual(before, after[:len(before)])
        self.assertEqual(Transaction.objects.count(), 0)
