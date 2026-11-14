"""Phase 1.2: buyer legal identity on accounts, frozen with the seller on the invoice at issue (B3-01, F4-06)."""
from core.models import CompanySettings, Role
from crmapp.models import Account

from .base import BizloopTestCase

LINE = [{'description': 'Site', 'quantity': '1', 'unit_price': '1000.00'}]


class LegalIdentityTests(BizloopTestCase):
    def setUp(self):
        self.acc = Account.objects.create(name='Sarl Ben', legal_name='SARL Ben & Fils', nif='000016001234567',
                                          address='12 rue X', city='Oran')

    def test_only_sales_and_finance_see_or_write_legal_fields(self):
        self.as_(Role.CONTRIBUTOR)
        row = self.client.get(f'/api/accounts/{self.acc.pk}/').data
        self.assertNotIn('nif', row)
        self.as_(Role.CONTRIBUTOR)
        self.client.patch(f'/api/accounts/{self.acc.pk}/', {'nif': 'hacked'}, format='json')
        self.acc.refresh_from_db()
        self.assertEqual(self.acc.nif, '000016001234567')
        self.as_(Role.SALES)
        self.assertEqual(self.client.get(f'/api/accounts/{self.acc.pk}/').data['nif'], '000016001234567')

    def test_issue_freezes_seller_and_buyer(self):
        CompanySettings.objects.filter(pk=1).update(legal_name='Bizloop SARL', nif='111', rib='00799999')
        self.as_(Role.SALES)
        inv = self.client.post('/api/invoices/', {'account': self.acc.pk, 'lines': LINE}, format='json').data
        self.assertEqual(inv['buyer'], {})
        data = self.client.post(f"/api/invoices/{inv['id']}/issue/").data
        self.assertEqual(data['buyer']['name'], 'SARL Ben & Fils')
        self.assertEqual(data['buyer']['address'], '12 rue X, Oran')
        self.assertEqual(data['seller']['nif'], '111')
        # Later edits do not change the issued document.
        Account.objects.filter(pk=self.acc.pk).update(legal_name='Other', nif='999')
        CompanySettings.objects.filter(pk=1).update(nif='222')
        again = self.client.get(f"/api/invoices/{inv['id']}/").data
        self.assertEqual((again['buyer']['nif'], again['seller']['nif']), ('000016001234567', '111'))
        r = self.client.patch(f"/api/invoices/{inv['id']}/", {'buyer': {'nif': 'x'}}, format='json')
        self.assertEqual(self.client.get(f"/api/invoices/{inv['id']}/").data['buyer']['nif'], '000016001234567', r.data)
