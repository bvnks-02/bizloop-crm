from datetime import date
from decimal import Decimal

from django.utils import timezone

from core.models import AuditLog, Role
from crmapp.models import Account
from delivery.models import Project
from finance import services
from finance.models import Category, MoneyAccount, RecurringExpense, Transaction
from sales.models import Campaign, Deal, Invoice, Lead, Service

from .base import BizloopTestCase


class SalesFlowTests(BizloopTestCase):
    def test_lead_to_deal_to_project_to_paid_invoice(self):
        self.as_(Role.SALES)
        landing = Service.objects.get(name='Landing page')
        camp = Campaign.objects.create(name='UGC #1', channel='INSTAGRAM')
        r = self.client.post('/api/leads/', {'name': 'Karim B', 'company': 'Oran Pizza', 'phone': '0550000000',
                                             'source': 'INSTAGRAM', 'campaign': camp.pk, 'interest': landing.pk})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['owner'], self.users[Role.SALES].pk)
        r = self.client.post(f'/api/leads/{r.data["id"]}/convert/', {})
        self.assertEqual(r.status_code, 201, r.data)
        deal_id = r.data['id']
        self.assertEqual(Decimal(r.data['value']), Decimal('20000.00'))
        self.assertEqual(Lead.objects.get().status, 'CONVERTED')

        r = self.client.post(f'/api/deals/{deal_id}/move/', {'stage': 'LOST'})
        self.assertEqual(r.status_code, 400)  # lost needs a reason
        r = self.client.post(f'/api/deals/{deal_id}/move/', {'stage': 'WON'})
        self.assertEqual(r.status_code, 200, r.data)
        project = Project.objects.get(deal_id=deal_id)
        self.assertEqual(project.owner, self.users[Role.SALES])

        deal = Deal.objects.get(pk=deal_id)
        r = self.client.post('/api/quotes/', {
            'account': deal.account_id, 'deal': deal_id, 'discount': '1000.00', 'tax_rate': '19.00',
            'lines': [{'description': 'Landing page', 'quantity': '1', 'unit_price': '20000.00', 'service': landing.pk}]},
            format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['subtotal'], '20000.00')
        self.assertEqual(r.data['total'], '22610.00')  # (20000 - 1000) * 1.19
        self.assertTrue(r.data['number'].startswith('Q-'))
        self.assertEqual(self.client.get(f'/api/quotes/{r.data["id"]}/pdf/').status_code, 200)

        quote_id = r.data['id']
        self.assertEqual(self.client.post(f'/api/quotes/{quote_id}/to-invoice/').status_code, 400)  # draft quote
        self.client.patch(f'/api/quotes/{quote_id}/', {'status': 'SENT'}, format='json')
        r = self.client.post(f'/api/quotes/{quote_id}/to-invoice/')
        self.assertEqual(r.status_code, 201, r.data)
        inv_id = r.data['id']
        self.assertEqual(r.data['project'], project.pk)
        cash = MoneyAccount.objects.get(name='Cash box')
        r = self.client.post('/api/payments/', {'invoice': inv_id, 'amount': '10000.00', 'money_account': cash.pk})
        self.assertEqual(r.status_code, 400)  # draft invoices cannot take payments
        self.assertEqual(self.client.post(f'/api/invoices/{inv_id}/issue/').status_code, 200)
        r = self.client.post('/api/payments/', {'invoice': inv_id, 'amount': '10000.00', 'money_account': cash.pk})
        self.assertEqual(r.status_code, 201, r.data)
        inv = Invoice.objects.get(pk=inv_id)
        self.assertEqual(inv.status, 'PARTIAL')
        r = self.client.post('/api/payments/', {'invoice': inv_id, 'amount': '99999.00', 'money_account': cash.pk})
        self.assertEqual(r.status_code, 400)  # over balance
        r = self.client.post('/api/payments/', {'invoice': inv_id, 'amount': '12610.00', 'money_account': cash.pk})
        self.assertEqual(r.status_code, 201)
        inv.refresh_from_db()
        self.assertEqual(inv.status, 'PAID')
        self.assertEqual(inv.balance_due, Decimal('0'))
        income = Transaction.objects.filter(kind='INCOME', project=project, voided=False)
        self.assertEqual(sum(t.amount for t in income), Decimal('22610.00'))
        self.assertEqual(self.client.get(f'/api/invoices/{inv_id}/pdf/').status_code, 200)

        # Void a payment: invoice goes back to partial and income is voided.
        pay = inv.payments.first()
        r = self.client.post(f'/api/payments/{pay.pk}/void/', {'reason': 'bounced'})
        self.assertEqual(r.status_code, 200)
        inv.refresh_from_db()
        self.assertEqual(inv.status, 'PARTIAL')
        self.assertTrue(Transaction.objects.get(payment=pay).voided)

    def test_invoice_numbers_are_sequential(self):
        acc = Account.objects.create(name='A')
        a = Invoice.objects.create(account=acc, status='ISSUED')
        b = Invoice.objects.create(account=acc, status='ISSUED')
        year = timezone.localdate().year
        self.assertEqual(a.number, f'INV-{year}-0001')
        self.assertEqual(b.number, f'INV-{year}-0002')

    def test_pipeline_summary(self):
        Deal.objects.create(title='a', owner=self.users[Role.SALES], value=100, stage='BRIEF')
        Deal.objects.create(title='b', owner=self.users[Role.SALES], value=50, stage='BRIEF')
        self.as_(Role.SALES)
        rows = {r['stage']: r for r in self.client.get('/api/deals/pipeline/').data}
        self.assertEqual(rows['BRIEF']['count'], 2)
        self.assertEqual(Decimal(rows['BRIEF']['value']), Decimal('150'))


class FinanceTests(BizloopTestCase):
    def setUp(self):
        self.cash = MoneyAccount.objects.get(name='Cash box')
        self.bank = MoneyAccount.objects.get(name='Bank account')
        self.hosting = Category.objects.get(name='Hosting & infrastructure')
        self.ads = Category.objects.get(name='Ads & UGC campaigns')

    def test_capital_balances_and_transfers(self):
        self.as_(Role.CEO)
        r = self.client.post('/api/finance/transactions/', {'kind': 'CAPITAL_IN', 'amount': '500000.00',
                                                            'money_account': self.bank.pk, 'partner': 'Founder'})
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': '3000.00',
                                                            'money_account': self.cash.pk, 'category': self.hosting.pk})
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/finance/transactions/transfer/', {'from_account': self.bank.pk,
                                                                     'to_account': self.cash.pk,
                                                                     'amount': '50000.00', 'date': '2026-11-01'})
        self.assertEqual(r.status_code, 201, r.data)
        balances = {a['name']: Decimal(a['balance']) for a in self.client.get('/api/finance/accounts/').data}
        self.assertEqual(balances['Bank account'], Decimal('450000.00'))
        self.assertEqual(balances['Cash box'], Decimal('47000.00'))
        s = self.client.get('/api/finance/reports/summary/').data['data']
        self.assertEqual(Decimal(s['capital']), Decimal('497000.00'))
        self.assertEqual(Decimal(s['invested_capital']), Decimal('500000.00'))

    def test_expense_needs_matching_category_and_void_keeps_record(self):
        self.as_(Role.SALES)
        r = self.client.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': '10',
                                                            'money_account': self.cash.pk})
        self.assertEqual(r.status_code, 400)
        income_cat = Category.objects.get(name='Other income')
        r = self.client.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': '10',
                                                            'money_account': self.cash.pk, 'category': income_cat.pk})
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': '10',
                                                            'money_account': self.cash.pk, 'category': self.ads.pk})
        tx_id = r.data['id']
        self.assertEqual(self.client.delete(f'/api/finance/transactions/{tx_id}/').status_code, 405)
        self.assertEqual(self.client.post(f'/api/finance/transactions/{tx_id}/void/', {}).status_code, 400)
        r = self.client.post(f'/api/finance/transactions/{tx_id}/void/', {'reason': 'duplicate'})
        self.assertTrue(r.data['voided'])
        self.assertTrue(AuditLog.objects.filter(action='void', model='finance.transaction').exists())
        r = self.client.patch(f'/api/finance/transactions/{tx_id}/', {'amount': '20'})
        self.assertEqual(r.status_code, 400)

    def test_commission_payout_becomes_expense_and_margin(self):
        contributor = self.users[Role.CONTRIBUTOR]
        project = Project.objects.create(name='Shop', owner=self.users[Role.COO])
        Transaction.objects.create(kind='INCOME', amount=Decimal('100000'), money_account=self.bank, project=project)
        Transaction.objects.create(kind='EXPENSE', amount=Decimal('20000'), money_account=self.bank, project=project,
                                   category=self.hosting)
        self.as_(Role.CEO)
        r = self.client.post('/api/finance/commissions/', {'project': project.pk, 'contributor': contributor.pk,
                                                           'basis': 'PERCENT_MARGIN', 'rate': '25'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['estimated_amount'], '20000.00')  # 25% of (100k - 20k)
        cid = r.data['id']
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/approve/').status_code, 200)
        r = self.client.post(f'/api/finance/commissions/{cid}/pay/', {'money_account': self.bank.pk})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'PAID')
        payout = Transaction.objects.get(commission_id=cid)
        self.assertEqual(payout.kind, 'EXPENSE')
        self.assertEqual(payout.category.name, 'Contributor payouts')
        econ = services.project_economics(project)
        self.assertEqual(econ['margin'], Decimal('60000.00'))
        self.assertEqual(self.client.post(f'/api/finance/commissions/{cid}/pay/',
                                          {'money_account': self.bank.pk}).status_code, 400)
        self.assertTrue(contributor.notifications.exists())

    def test_recurring_expenses_are_idempotent(self):
        rec = RecurringExpense.objects.create(name='VPS', amount=Decimal('4500'), category=self.hosting,
                                              money_account=self.bank, next_date=date(2026, 1, 31))
        created = services.run_recurring(date(2026, 3, 5))
        # Jan 31 and Feb 28 fell due: only the latest is proposed, nothing is posted (audit B5-05).
        self.assertEqual([(p.due_date, p.skipped_periods) for p in created], [(date(2026, 2, 28), 1)])
        self.assertFalse(Transaction.objects.filter(recurring=rec).exists())
        rec.refresh_from_db()
        self.assertEqual(rec.next_date, date(2026, 3, 31))
        self.assertEqual(services.run_recurring(date(2026, 3, 5)), [])

    def test_pnl_runway_cac_budget(self):
        today = timezone.localdate()
        last_month = services.add_months(today.replace(day=1), -1)
        camp = Campaign.objects.create(name='UGC', channel='TIKTOK')
        Transaction.objects.create(kind='CAPITAL_IN', amount=Decimal('300000'), money_account=self.bank)
        Transaction.objects.create(kind='EXPENSE', amount=Decimal('30000'), money_account=self.bank,
                                   category=self.ads, campaign=camp, date=last_month)
        Transaction.objects.create(kind='INCOME', amount=Decimal('20000'), money_account=self.bank, date=last_month)
        Deal.objects.create(title='w1', owner=self.users[Role.SALES], stage='WON', campaign=camp, value=20000)
        Deal.objects.create(title='w2', owner=self.users[Role.SALES], stage='WON', campaign=camp, value=20000)
        pnl = services.pnl(last_month, today)
        self.assertEqual(pnl['totals']['profit'], Decimal('-10000.00'))
        self.assertEqual(services.monthly_burn(), Decimal('3333.33'))
        s = services.summary()
        self.assertEqual(s['capital'], Decimal('290000.00'))
        self.assertEqual(s['runway_months'], Decimal('87.00'))
        cac = services.acquisition_cost(last_month, today)
        self.assertEqual(cac['campaigns'][0]['cac'], Decimal('15000.00'))
        from finance.models import Budget
        Budget.objects.create(category=self.hosting, monthly_limit=Decimal('1000'))
        Transaction.objects.create(kind='EXPENSE', amount=Decimal('900'), money_account=self.bank, category=self.hosting)
        alerts = services.budget_status(only_alerts=True)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]['percent'], Decimal('90.00'))

    def test_receipts_are_private(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        import tempfile
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            self.as_(Role.SALES)
            r = self.client.post('/api/finance/transactions/', {
                'kind': 'EXPENSE', 'amount': '500', 'money_account': self.cash.pk, 'category': self.ads.pk,
                'receipt': SimpleUploadedFile('فاتورة.png', b'\x89PNG\r\n\x1a\n fake', content_type='image/png')}, format='multipart')
            self.assertEqual(r.status_code, 201, r.data)
            url = '/api' + r.data['receipt']
            self.assertFalse(r.data['receipt'].startswith('/media'))
            self.assertEqual(self.client.get(url).status_code, 200)
            self.as_(Role.COO)
            self.assertEqual(self.client.get(url).status_code, 403)
            bad = SimpleUploadedFile('x.exe', b'MZ', content_type='application/octet-stream')
            self.as_(Role.SALES)
            r = self.client.post('/api/finance/transactions/', {'kind': 'EXPENSE', 'amount': '1', 'money_account': self.cash.pk,
                                                                'category': self.ads.pk, 'receipt': bad}, format='multipart')
            self.assertEqual(r.status_code, 400)
            # A renamed executable and an iPhone HEIC are refused by content, not by name.
            for name, body in (('fake.png', b'MZ\x90\x00 not an image'), ('IMG_1.heic', b'\x00\x00\x00\x18ftypheic')):
                r = self.client.post('/api/finance/transactions/', {
                    'kind': 'EXPENSE', 'amount': '1', 'money_account': self.cash.pk, 'category': self.ads.pk,
                    'receipt': SimpleUploadedFile(name, body)}, format='multipart')
                self.assertEqual(r.status_code, 400, name)

    def test_receipt_name_is_random_and_header_is_quoted(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        import tempfile
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            self.as_(Role.SALES)
            r = self.client.post('/api/finance/transactions/', {
                'kind': 'EXPENSE', 'amount': '500', 'money_account': self.cash.pk, 'category': self.ads.pk,
                'receipt': SimpleUploadedFile('وصل.jpg', b'%PDF-1.4 really a pdf')}, format='multipart')
            self.assertEqual(r.status_code, 201, r.data)
            tx = Transaction.objects.get(pk=r.data['id'])
            self.assertRegex(tx.receipt.name, r'^receipts/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$')
            tx.receipt.name = 'receipts/2026/01/وصل.jpg'  # an upload from before B5-10
            tx.save(update_fields=['receipt'])
            with override_settings(USE_X_ACCEL_REDIRECT=True):
                resp = self.client.get(f'/api/finance/transactions/{tx.pk}/receipt/')
            self.assertEqual(resp['X-Accel-Redirect'], '/protected-media/receipts/2026/01/%D9%88%D8%B5%D9%84.jpg')
            self.assertIn(f'receipt-{tx.pk}.jpg', resp['Content-Disposition'])

    def test_reports_endpoints(self):
        self.as_(Role.SALES)
        for name in ('summary', 'pnl', 'cashflow', 'categories', 'branches', 'acquisition', 'projects'):
            r = self.client.get(f'/api/finance/reports/{name}/')
            self.assertEqual(r.status_code, 200, name)
        self.assertEqual(self.client.get('/api/finance/reports/nope/').status_code, 404)
        self.assertEqual(self.client.get('/api/finance/transactions/export-xlsx/').status_code, 200)
