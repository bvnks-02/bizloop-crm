"""Phase 1.4: credit notes correct a paid invoice without editing it; refunds pay the client back (B4-06)."""
from decimal import Decimal

from django.utils import timezone

from core.models import Role
from crmapp.models import Account
from finance.models import MoneyAccount, Transaction
from finance.services import summary
from sales.models import CreditNote, Invoice

from .base import BizloopTestCase

LINES = [{'description': 'Site', 'quantity': '1', 'unit_price': '1000.00'},
         {'description': 'Hosting', 'quantity': '1', 'unit_price': '200.00'}]


class CreditNoteTests(BizloopTestCase):
    def setUp(self):
        self.as_(Role.SALES)
        self.cash = MoneyAccount.objects.get(name='Cash box')
        acc = Account.objects.create(name='Client')
        inv = self.client.post('/api/invoices/', {'account': acc.pk, 'lines': LINES, 'tax_rate': '0'},
                               format='json').data
        self.inv = self.client.post(f"/api/invoices/{inv['id']}/issue/").data
        self.year = timezone.localdate().year

    def pay(self, amount):
        return self.client.post('/api/payments/', {'invoice': self.inv['id'], 'amount': amount,
                                                   'money_account': self.cash.pk})

    def credit(self, amount, issue=True):
        r = self.client.post('/api/credit-notes/', {
            'invoice': self.inv['id'], 'reason': 'Hosting not delivered',
            'lines': [{'description': 'Hosting', 'quantity': '1', 'unit_price': amount}]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        if issue:
            r = self.client.post(f"/api/credit-notes/{r.data['id']}/issue/")
        return r

    def invoice(self):
        return self.client.get(f"/api/invoices/{self.inv['id']}/").data

    def test_partial_credit_lowers_what_is_owed(self):
        r = self.credit('200.00')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['number'], f'AV-{self.year}-0001')
        inv = self.invoice()
        self.assertEqual((inv['total'], inv['net_total'], inv['balance_due']), ('1200.00', '1000.00', '1000.00'))
        self.assertEqual(self.pay('1000.00').status_code, 201)
        self.assertEqual(self.invoice()['status'], 'PAID')
        self.assertEqual(self.invoice()['lines'][1]['unit_price'], '200.00')  # the invoice itself is unchanged

    def test_credit_after_payment_then_refund(self):
        self.pay('1200.00')
        self.credit('200.00')
        inv = self.invoice()
        self.assertEqual((inv['status'], inv['refundable']), ('PAID', '200.00'))
        r = self.client.post('/api/refunds/', {'invoice': self.inv['id'], 'amount': '250.00',
                                               'money_account': self.cash.pk})
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/refunds/', {'invoice': self.inv['id'], 'amount': '200.00',
                                               'money_account': self.cash.pk})
        self.assertEqual(r.status_code, 201, r.data)
        tx = Transaction.objects.get(refund_id=r.data['id'])
        self.assertEqual((tx.kind, tx.amount, tx.category.name), ('EXPENSE', Decimal('200.00'), 'Client refunds'))
        inv = self.invoice()
        self.assertEqual((inv['amount_paid'], inv['refundable'], inv['status']), ('1000.00', '0.00', 'PAID'))
        # The payment cannot be voided now: part of it went back to the client.
        pay_id = inv['payments'][0]['id']
        self.assertEqual(self.client.post(f'/api/payments/{pay_id}/void/', {'reason': 'x'}).status_code, 400)

    def test_full_credit_closes_the_invoice(self):
        self.credit('1200.00')
        inv = self.invoice()
        self.assertEqual((inv['status'], inv['balance_due']), ('CREDITED', '0.00'))
        self.assertEqual(self.pay('1.00').status_code, 400)
        self.assertEqual(summary()['receivable'], Decimal('0.00'))

    def test_cannot_credit_more_than_left(self):
        self.credit('1000.00')
        r = self.credit('300.00')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(CreditNote.objects.filter(status='ISSUED').count(), 1)

    def test_issued_note_is_frozen_and_drafts_only_deleted(self):
        draft = self.credit('100.00', issue=False).data
        self.assertIsNone(draft['number'])
        r = self.client.patch(f"/api/credit-notes/{draft['id']}/", {'reason': 'Other reason'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.client.post(f"/api/credit-notes/{draft['id']}/issue/")
        r = self.client.patch(f"/api/credit-notes/{draft['id']}/", {'reason': 'x'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(f"/api/credit-notes/{draft['id']}/").status_code, 400)
        self.assertEqual(self.client.post(f"/api/invoices/{self.inv['id']}/void/", {'reason': 'x'}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/credit-notes/{draft['id']}/pdf/").status_code, 200)

    def test_draft_invoice_cannot_be_credited_and_contributor_has_no_access(self):
        acc = Account.objects.create(name='Other')
        draft = Invoice.objects.create(account=acc)
        r = self.client.post('/api/credit-notes/', {'invoice': draft.pk, 'reason': 'x', 'lines': LINES},
                             format='json')
        self.assertEqual(r.status_code, 400)
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/credit-notes/').status_code, 403)
