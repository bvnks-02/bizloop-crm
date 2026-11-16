"""Phase 1.1 company settings and 1.3 numbering at issue (audit F8-01, V1-19, B4-05)."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from core.models import AuditLog, CompanySettings, Role
from crmapp.models import Account
from sales.models import DocumentCounter, Invoice, InvoiceLine, Quote

from .base import BizloopTestCase

LINE = [{'description': 'Site', 'quantity': '1', 'unit_price': '1000.00'}]


class CompanySettingsTests(BizloopTestCase):
    def test_everyone_reads_only_ceo_writes(self):
        for role in (Role.SALES, Role.CONTRIBUTOR, Role.COO):
            self.as_(role)
            self.assertEqual(self.client.get('/api/company/').status_code, 200, role)
            r = self.client.patch('/api/company/', {'nif': '000'}, format='json')
            self.assertEqual(r.status_code, 403, role)
        self.as_(Role.HR)  # HR has CEO-level access since the full-access change on main
        self.assertEqual(self.client.patch('/api/company/', {'nif': '001'}, format='json').status_code, 200)
        AuditLog.objects.filter(model='core.companysettings').delete()
        self.as_(Role.CEO)
        r = self.client.patch('/api/company/', {'nif': '001234567890123', 'default_tax_rate': '19.00'},
                              format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(CompanySettings.load().nif, '001234567890123')
        row = AuditLog.objects.get(model='core.companysettings')
        self.assertEqual(row.changes['nif'], ['001', '001234567890123'])

    def test_prefixes_are_validated(self):
        self.as_(Role.CEO)
        self.assertEqual(self.client.patch('/api/company/', {'invoice_prefix': 'fa c'}, format='json').status_code,
                         400)
        self.assertEqual(self.client.patch('/api/company/', {'invoice_prefix': 'Q'}, format='json').status_code, 400)

    def test_new_documents_take_company_defaults(self):
        c = CompanySettings.load()
        c.default_tax_rate = Decimal('19.00')
        c.quote_validity_days = 15
        c.save()
        acc = Account.objects.create(name='Client')
        self.as_(Role.SALES)
        r = self.client.post('/api/quotes/', {'account': acc.pk, 'lines': LINE}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['tax_rate'], '19.00')
        self.assertEqual(r.data['valid_until'], str(timezone.localdate() + timedelta(days=15)))
        r = self.client.post('/api/invoices/', {'account': acc.pk, 'lines': LINE, 'tax_rate': '0'}, format='json')
        self.assertEqual(r.data['tax_rate'], '0.00')  # an explicit value wins


class NumberingTests(BizloopTestCase):
    def setUp(self):
        self.acc = Account.objects.create(name='Client')
        self.year = timezone.localdate().year
        self.as_(Role.SALES)

    def draft(self):
        r = self.client.post('/api/invoices/', {'account': self.acc.pk, 'lines': LINE}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def issue(self, pk):
        r = self.client.post(f'/api/invoices/{pk}/issue/')
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def test_drafts_have_no_number_and_deleting_one_leaves_no_hole(self):
        a, b, c = self.draft(), self.draft(), self.draft()
        self.assertIsNone(a['number'])
        self.assertEqual(self.client.delete(f"/api/invoices/{b['id']}/").status_code, 204)
        self.assertEqual(self.issue(c['id'])['number'], f'INV-{self.year}-0001')
        self.assertEqual(self.issue(a['id'])['number'], f'INV-{self.year}-0002')

    def test_issue_freezes_date_and_sets_due_date(self):
        old = timezone.localdate() - timedelta(days=40)
        d = self.draft()
        Invoice.objects.filter(pk=d['id']).update(issue_date=old)
        data = self.issue(d['id'])
        self.assertEqual(data['issue_date'], str(timezone.localdate()))
        self.assertEqual(data['due_date'], str(timezone.localdate() + timedelta(days=30)))
        r = self.client.patch(f"/api/invoices/{d['id']}/", {'issue_date': str(old)}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_prefix_change_continues_the_sequence(self):
        self.issue(self.draft()['id'])
        CompanySettings.objects.filter(pk=1).update(invoice_prefix='FAC')
        self.assertEqual(self.issue(self.draft()['id'])['number'], f'FAC-{self.year}-0002')

    def test_counter_starts_after_existing_numbers(self):
        # Data from before the counter existed.
        inv = Invoice.objects.create(account=self.acc, status='ISSUED', number=f'INV-{self.year}-0007')
        InvoiceLine.objects.create(invoice=inv, description='x', unit_price=1)
        DocumentCounter.objects.all().delete()
        self.assertEqual(self.issue(self.draft()['id'])['number'], f'INV-{self.year}-0008')

    def test_quotes_are_numbered_at_creation(self):
        r = self.client.post('/api/quotes/', {'account': self.acc.pk, 'lines': LINE}, format='json')
        self.assertEqual(r.data['number'], f'Q-{self.year}-0001')
        self.assertEqual(str(Quote.objects.get()), r.data['number'])
        self.assertEqual(str(Invoice(pk=5)), 'Draft #5')
