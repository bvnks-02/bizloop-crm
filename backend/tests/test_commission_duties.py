"""Phase 0.5: separation of duties on payouts (audit B5-01, Z1-01, decision D2).

Sales proposes, the CEO approves and pays, nobody approves or pays their own commission.
"""
from decimal import Decimal

from core.models import AuditLog, Role
from delivery.models import Project
from finance.models import Commission, MoneyAccount, Transaction

from .base import BizloopTestCase


class CommissionDutiesTests(BizloopTestCase):
    def setUp(self):
        self.bank = MoneyAccount.objects.get(name='Bank account')
        self.project = Project.objects.create(name='Shop', owner=self.users[Role.COO])
        self.contrib = self.users[Role.CONTRIBUTOR]

    def propose(self, who=Role.SALES, contributor=None, amount='50000.00'):
        self.as_(who)
        r = self.client.post('/api/finance/commissions/', {
            'project': self.project.pk, 'contributor': (contributor or self.contrib).pk,
            'basis': 'FIXED', 'fixed_amount': amount, 'status': 'APPROVED'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['status'], 'PENDING')  # status cannot be set on create
        return r.data['id']

    def test_sales_cannot_pay_own_pending_commission(self):
        cid = self.propose(contributor=self.users[Role.SALES])
        r = self.client.post(f'/api/finance/commissions/{cid}/pay/', {'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Transaction.objects.filter(commission_id=cid).exists())

    def test_sales_cannot_approve_or_patch_status(self):
        cid = self.propose()
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/approve/').status_code, 403)
        self.client.patch(f'/api/finance/commissions/{cid}/', {'status': 'APPROVED'})
        self.assertEqual(Commission.objects.get(pk=cid).status, 'PENDING')

    def test_ceo_cannot_pay_pending(self):
        cid = self.propose()
        self.as_(Role.CEO)
        r = self.client.post(f'/api/finance/commissions/{cid}/pay/', {'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 400)

    def test_ceo_approves_then_pays_and_audit_tells_the_truth(self):
        cid = self.propose()
        self.as_(Role.CEO)
        r = self.client.post(f'/api/finance/commissions/{cid}/approve/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['approved_by'], self.users[Role.CEO].pk)
        r = self.client.post(f'/api/finance/commissions/{cid}/pay/', {'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'PAID')
        rows = AuditLog.objects.filter(model='finance.commission', object_id=str(cid), action='update').order_by('id')
        statuses = [row.changes.get('status') for row in rows if 'status' in row.changes]
        self.assertEqual(statuses, [['PENDING', 'APPROVED'], ['APPROVED', 'PAID']])

    def test_nobody_approves_own_commission(self):
        cid = self.propose(who=Role.CEO, contributor=self.users[Role.CEO])
        r = self.client.post(f'/api/finance/commissions/{cid}/approve/')
        self.assertEqual(r.status_code, 403)

    def test_approved_commission_terms_are_frozen(self):
        cid = self.propose()
        self.as_(Role.CEO)
        self.client.post(f'/api/finance/commissions/{cid}/approve/')
        self.as_(Role.SALES)
        r = self.client.patch(f'/api/finance/commissions/{cid}/', {'fixed_amount': '90000.00'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Commission.objects.get(pk=cid).fixed_amount, Decimal('50000.00'))

    def test_cancel(self):
        cid = self.propose()
        r = self.client.post(f'/api/finance/commissions/{cid}/cancel/', {'reason': 'duplicate'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'CANCELLED')
        self.as_(Role.CEO)
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/approve/').status_code, 400)


class CapitalDutiesTests(BizloopTestCase):
    def setUp(self):
        self.bank = MoneyAccount.objects.get(name='Bank account')

    def test_sales_cannot_move_capital_or_opening_balances(self):
        self.as_(Role.SALES)
        for kind in ('CAPITAL_IN', 'CAPITAL_OUT'):
            r = self.client.post('/api/finance/transactions/', {'kind': kind, 'amount': '1000.00',
                                                                'money_account': self.bank.pk, 'partner': 'X'})
            self.assertEqual(r.status_code, 403, kind)
        r = self.client.patch(f'/api/finance/accounts/{self.bank.pk}/', {'opening_balance': '999999.00'})
        self.assertEqual(r.status_code, 403)
        r = self.client.post('/api/finance/accounts/', {'name': 'Safe', 'kind': 'CASH', 'opening_balance': '5.00'})
        self.assertEqual(r.status_code, 403)
        # Ordinary account edits stay allowed.
        r = self.client.patch(f'/api/finance/accounts/{self.bank.pk}/', {'notes': 'BNA'})
        self.assertEqual(r.status_code, 200)

    def test_ceo_moves_capital(self):
        self.as_(Role.CEO)
        r = self.client.post('/api/finance/transactions/', {'kind': 'CAPITAL_IN', 'amount': '1000.00',
                                                            'money_account': self.bank.pk, 'partner': 'X'})
        self.assertEqual(r.status_code, 201, r.data)
