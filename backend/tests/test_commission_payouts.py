"""Phase 1.7: commissions follow client cash, payouts can be reversed, contributors see their own (B5-02..04)."""
from decimal import Decimal

from core.models import Profile, Role
from crmapp.models import Account
from delivery.models import Project
from finance.models import Commission, CommissionPayout, MoneyAccount, Transaction
from finance.services import project_economics, summary

from .base import BizloopTestCase


class CommissionPayoutTests(BizloopTestCase):
    def setUp(self):
        self.bank = MoneyAccount.objects.get(name='Bank account')
        self.project = Project.objects.create(name='Shop', owner=self.users[Role.COO])
        self.contrib = self.users[Role.CONTRIBUTOR]
        self.as_(Role.SALES)
        acc = Account.objects.create(name='Client')
        inv = self.client.post('/api/invoices/', {
            'account': acc.pk, 'project': self.project.pk, 'tax_rate': '0',
            'lines': [{'description': 'Site', 'quantity': '1', 'unit_price': '100000.00'}]}, format='json').data
        self.invoice = self.client.post(f"/api/invoices/{inv['id']}/issue/").data

    def client_pays(self, amount):
        self.as_(Role.SALES)
        r = self.client.post('/api/payments/', {'invoice': self.invoice['id'], 'amount': amount,
                                                'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 201, r.data)

    def approved(self, rate='10', contributor=None):
        self.as_(Role.SALES)
        r = self.client.post('/api/finance/commissions/', {'project': self.project.pk, 'basis': 'PERCENT_REVENUE',
                                                           'contributor': (contributor or self.contrib).pk,
                                                           'rate': rate})
        self.assertEqual(r.status_code, 201, r.data)
        self.as_(Role.CEO)
        self.assertEqual(self.client.post(f"/api/finance/commissions/{r.data['id']}/approve/").status_code, 200)
        return r.data['id']

    def pay(self, cid, **extra):
        self.as_(Role.CEO)
        return self.client.post(f'/api/finance/commissions/{cid}/pay/', {'money_account': self.bank.pk, **extra})

    def test_second_client_payment_makes_a_second_payout(self):
        cid = self.approved()
        self.assertEqual(self.pay(cid).status_code, 400)  # nothing collected yet, nothing due
        self.client_pays('50000.00')
        r = self.pay(cid)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['status'], r.data['paid_to_date'], r.data['due']), ('PAID', '5000.00', '0.00'))
        self.client_pays('50000.00')
        self.as_(Role.CEO)
        c = self.client.get(f'/api/finance/commissions/{cid}/').data
        self.assertEqual((c['status'], c['earned'], c['due']), ('PAID', '10000.00', '5000.00'))
        r = self.pay(cid)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['payouts']), 2)
        self.assertEqual(Transaction.objects.filter(commission_id=cid, voided=False).count(), 2)
        self.assertEqual(summary()['pending_commissions'], Decimal('0.00'))

    def test_partial_payout_and_overpay_refused(self):
        cid = self.approved()
        self.client_pays('100000.00')
        self.assertEqual(self.pay(cid, amount='20000.00').status_code, 400)
        r = self.pay(cid, amount='4000.00')
        self.assertEqual((r.data['status'], r.data['due']), ('APPROVED', '6000.00'))
        self.assertEqual(self.pay(cid, amount='NaN').status_code, 400)

    def test_reverse_payout(self):
        cid = self.approved()
        self.client_pays('100000.00')
        payout = self.pay(cid).data['payouts'][0]['id']
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/reverse/', {'payout': payout}).status_code,
                         400)  # reason required
        r = self.client.post(f'/api/finance/commissions/{cid}/reverse/', {'payout': payout, 'reason': 'Wrong account'})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['status'], r.data['paid_to_date'], r.data['due']), ('APPROVED', '0.00', '10000.00'))
        self.assertTrue(Transaction.objects.get(commission_payout_id=payout).voided)
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/reverse/',
                                          {'payout': payout, 'reason': 'again'}).status_code, 400)
        # Only the CEO reverses.
        self.as_(Role.SALES)
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/reverse/',
                                          {'payout': payout, 'reason': 'x'}).status_code, 403)

    def test_refund_lowers_revenue_and_commission(self):
        cid = self.approved()
        self.client_pays('100000.00')
        self.as_(Role.SALES)
        cn = self.client.post('/api/credit-notes/', {'invoice': self.invoice['id'], 'reason': 'Scope cut', 'lines': [
            {'description': 'Site', 'quantity': '1', 'unit_price': '20000.00'}]}, format='json').data
        self.client.post(f"/api/credit-notes/{cn['id']}/issue/")
        r = self.client.post('/api/refunds/', {'invoice': self.invoice['id'], 'amount': '20000.00',
                                               'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 201, r.data)
        econ = project_economics(self.project)
        self.assertEqual((econ['revenue'], econ['direct_expenses']), (Decimal('80000.00'), Decimal('0.00')))
        self.as_(Role.CEO)
        self.assertEqual(self.client.get(f'/api/finance/commissions/{cid}/').data['earned'], '8000.00')

    def test_rates_on_one_project_cannot_exceed_100(self):
        self.approved(rate='60')
        self.as_(Role.SALES)
        r = self.client.post('/api/finance/commissions/', {'project': self.project.pk, 'basis': 'PERCENT_REVENUE',
                                                           'contributor': self.contrib2.pk, 'rate': '50'})
        self.assertEqual(r.status_code, 400)
        self.assertIn('40', str(r.data['rate']))

    def test_rate_prefilled_from_profile(self):
        Profile.objects.filter(user=self.contrib).update(default_commission_rate=Decimal('7.5'))
        self.as_(Role.SALES)
        r = self.client.post('/api/finance/commissions/', {'project': self.project.pk, 'basis': 'PERCENT_REVENUE',
                                                           'contributor': self.contrib.pk})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['rate'], '7.50')

    def test_contributor_sees_only_own_commissions(self):
        mine = self.approved(rate='10')
        self.approved(rate='5', contributor=self.contrib2)
        self.client_pays('100000.00')
        self.pay(mine)
        self.as_(Role.CONTRIBUTOR)
        r = self.client.get('/api/me/commissions/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual([c['id'] for c in r.data], [mine])
        self.assertEqual((r.data[0]['earned'], r.data[0]['paid_to_date']), ('10000.00', '10000.00'))
        self.assertNotIn('notes', r.data[0])
        self.assertEqual(self.client.get('/api/finance/commissions/').status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get('/api/me/commissions/').status_code, 401)

    def test_commission_with_payouts_cannot_be_cancelled_or_deleted(self):
        cid = self.approved()
        self.client_pays('100000.00')
        self.pay(cid, amount='1000.00')
        self.as_(Role.CEO)
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/cancel/', {'reason': 'x'}).status_code, 400)
        self.assertEqual(self.client.delete(f'/api/finance/commissions/{cid}/').status_code, 400)
        self.assertEqual(CommissionPayout.objects.filter(commission_id=cid).count(), 1)
        self.assertEqual(Commission.objects.get(pk=cid).status, 'APPROVED')
