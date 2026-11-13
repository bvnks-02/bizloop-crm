"""Phase 0.4: invoices and quotes cannot be rewritten once they leave draft (audit B4-01..B4-04)."""
from decimal import Decimal

from core.models import Role
from crmapp.models import Account
from finance.models import MoneyAccount, Transaction
from sales.models import Invoice, Quote

from .base import BizloopTestCase

LINE = {'description': 'Landing page', 'quantity': '1', 'unit_price': '20000.00'}


class InvoiceIntegrityTests(BizloopTestCase):
    def setUp(self):
        self.as_(Role.SALES)
        self.acc = Account.objects.create(name='Client A')
        self.other = Account.objects.create(name='Client B')
        self.cash = MoneyAccount.objects.get(name='Cash box')

    def draft(self, **extra):
        r = self.client.post('/api/invoices/', {'account': self.acc.pk, 'lines': [LINE], **extra}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data['id']

    def issued(self):
        inv_id = self.draft()
        r = self.client.post(f'/api/invoices/{inv_id}/issue/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'ISSUED')
        return inv_id

    def pay(self, inv_id, amount):
        return self.client.post('/api/payments/', {'invoice': inv_id, 'amount': amount,
                                                   'money_account': self.cash.pk})

    def paid(self):
        inv_id = self.issued()
        self.assertEqual(self.pay(inv_id, '20000.00').status_code, 201)
        return inv_id

    def test_status_cannot_be_set_on_create_or_patch(self):
        r = self.client.post('/api/invoices/', {'account': self.acc.pk, 'lines': [LINE], 'status': 'PAID'},
                             format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data['status'], 'DRAFT')
        inv_id = r.data['id']
        r = self.client.patch(f'/api/invoices/{inv_id}/', {'status': 'ISSUED'}, format='json')
        self.assertEqual(Invoice.objects.get(pk=inv_id).status, 'DRAFT')

    def test_paid_invoice_cannot_be_reopened_or_voided_by_patch(self):
        inv_id = self.paid()
        for status in ('DRAFT', 'VOID', 'ISSUED'):
            self.client.patch(f'/api/invoices/{inv_id}/', {'status': status}, format='json')
            self.assertEqual(Invoice.objects.get(pk=inv_id).status, 'PAID', status)

    def test_issued_invoice_amounts_and_client_are_frozen(self):
        inv_id = self.paid()
        for field, value in [('discount', '5000.00'), ('tax_rate', '19.00'), ('account', self.other.pk),
                             ('issue_date', '2025-01-01'), ('lines', [LINE, LINE])]:
            r = self.client.patch(f'/api/invoices/{inv_id}/', {field: value}, format='json')
            self.assertEqual(r.status_code, 400, field)
        inv = Invoice.objects.get(pk=inv_id)
        self.assertEqual(inv.total, Decimal('20000.00'))
        self.assertEqual(inv.account, self.acc)

    def test_issued_invoice_notes_and_due_date_stay_editable(self):
        inv_id = self.issued()
        r = self.client.patch(f'/api/invoices/{inv_id}/', {'notes': 'Pay by CCP', 'due_date': '2026-12-31'},
                              format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['notes'], 'Pay by CCP')

    def test_void_refused_while_payments_are_live(self):
        inv_id = self.paid()
        self.assertEqual(self.client.post(f'/api/invoices/{inv_id}/void/', {'reason': 'x'}).status_code, 400)
        self.assertFalse(Transaction.objects.filter(payment__invoice_id=inv_id, voided=True).exists())

    def test_void_needs_reason_and_is_final(self):
        inv_id = self.issued()
        self.assertEqual(self.client.post(f'/api/invoices/{inv_id}/void/', {}).status_code, 400)
        r = self.client.post(f'/api/invoices/{inv_id}/void/', {'reason': 'wrong client'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.client.post(f'/api/invoices/{inv_id}/issue/').status_code, 400)
        self.assertEqual(self.pay(inv_id, '1.00').status_code, 400)

    def test_issue_only_from_draft_and_needs_a_positive_total(self):
        inv_id = self.issued()
        self.assertEqual(self.client.post(f'/api/invoices/{inv_id}/issue/').status_code, 400)
        free = self.draft(discount='20000.00')
        self.assertEqual(self.client.post(f'/api/invoices/{free}/issue/').status_code, 400)

    def test_only_drafts_can_be_deleted(self):
        inv_id = self.issued()
        self.assertEqual(self.client.delete(f'/api/invoices/{inv_id}/').status_code, 400)
        self.assertEqual(self.client.delete(f'/api/invoices/{self.draft()}/').status_code, 204)

    def test_payment_rechecks_balance_under_lock(self):
        """Double tap: both requests validate against the same balance; the second save must be refused."""
        from rest_framework.exceptions import ValidationError
        from sales.serializers import PaymentSerializer
        from sales.services import record_payment
        inv_id = self.issued()
        data = {'invoice': inv_id, 'amount': '15000.00', 'money_account': self.cash.pk}
        first, second = PaymentSerializer(data=data), PaymentSerializer(data=data)
        self.assertTrue(first.is_valid(), first.errors)
        self.assertTrue(second.is_valid(), second.errors)
        record_payment(first, self.users[Role.SALES])
        with self.assertRaises(ValidationError):
            record_payment(second, self.users[Role.SALES])
        self.assertEqual(Invoice.objects.get(pk=inv_id).amount_paid, Decimal('15000.00'))


class QuoteToInvoiceTests(BizloopTestCase):
    def setUp(self):
        self.as_(Role.SALES)
        self.acc = Account.objects.create(name='Client A')

    def quote(self):
        r = self.client.post('/api/quotes/', {'account': self.acc.pk, 'lines': [LINE]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data['id']

    def test_draft_quote_cannot_be_invoiced(self):
        q = self.quote()
        self.assertEqual(self.client.post(f'/api/quotes/{q}/to-invoice/').status_code, 400)
        self.assertFalse(Invoice.objects.exists())

    def test_sent_quote_is_invoiced_once(self):
        q = self.quote()
        self.assertEqual(self.client.patch(f'/api/quotes/{q}/', {'status': 'SENT'}, format='json').status_code, 200)
        self.assertEqual(self.client.post(f'/api/quotes/{q}/to-invoice/').status_code, 201)
        self.assertEqual(Quote.objects.get(pk=q).status, 'ACCEPTED')
        self.assertEqual(self.client.post(f'/api/quotes/{q}/to-invoice/').status_code, 400)
        self.assertEqual(Invoice.objects.count(), 1)

    def test_invoicing_again_allowed_after_the_first_invoice_is_void(self):
        q = self.quote()
        self.client.patch(f'/api/quotes/{q}/', {'status': 'SENT'}, format='json')
        inv = self.client.post(f'/api/quotes/{q}/to-invoice/').data['id']
        self.client.post(f'/api/invoices/{inv}/issue/')
        self.client.post(f'/api/invoices/{inv}/void/', {'reason': 'redo'})
        self.assertEqual(self.client.post(f'/api/quotes/{q}/to-invoice/').status_code, 201)

    def test_rejected_quote_cannot_be_invoiced(self):
        q = self.quote()
        self.client.patch(f'/api/quotes/{q}/', {'status': 'SENT'}, format='json')
        self.client.patch(f'/api/quotes/{q}/', {'status': 'REJECTED'}, format='json')
        self.assertEqual(self.client.post(f'/api/quotes/{q}/to-invoice/').status_code, 400)

    def test_sent_quote_lines_are_frozen_and_status_moves_forward_only(self):
        q = self.quote()
        self.client.patch(f'/api/quotes/{q}/', {'status': 'SENT'}, format='json')
        r = self.client.patch(f'/api/quotes/{q}/', {'lines': [LINE, LINE]}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f'/api/quotes/{q}/', {'discount': '100.00'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(f'/api/quotes/{q}/', {'status': 'DRAFT'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(f'/api/quotes/{q}/').status_code, 400)
