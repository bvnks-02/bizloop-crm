from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from core.models import Role
from crmapp.models import Account, Activity, Contact
from delivery.models import Project, Task
from notifications import jobs
from notifications.digests import build_digests
from notifications.models import Notification
from sales.models import Deal, Lead
from voice.engine import extract_rules

from .base import BizloopTestCase


class QueryCountTests(BizloopTestCase):
    """Constitution VIII: list endpoints must not grow queries with row count (no N+1)."""

    def _count(self, url):
        with CaptureQueriesContext(connection) as ctx:
            r = self.client.get(url)
        self.assertEqual(r.status_code, 200, url)
        return len(ctx.captured_queries)

    def _seed(self, n):
        sales = self.users[Role.SALES]
        for i in range(n):
            a = Account.objects.create(name=f'Acc {i}', owner=sales, createdBy=sales)
            c = Contact.objects.create(first_name=f'C{i}', account=a, createdBy=sales)
            Activity.objects.create(type='CALL', description='x', contact=c, createdBy=sales)
            Deal.objects.create(title=f'D{i}', account=a, contact=c, owner=sales, value=10)
            Lead.objects.create(name=f'L{i}', phone='1', owner=sales)
            p = Project.objects.create(name=f'P{i}', account=a, owner=sales)
            p.members.add(sales)
            Task.objects.create(title=f'T{i}', project=p, assignee=sales)
            self._seed_money(i, a, p, sales)

    def _seed_money(self, i, account, project, sales):
        from decimal import Decimal
        from finance.models import Commission, MoneyAccount, Transaction
        from notifications.models import Notification
        from sales.models import Campaign, Invoice, InvoiceLine, Payment, Quote, QuoteLine
        cash = MoneyAccount.objects.get(name='Cash box')
        Campaign.objects.create(name=f'C{i}')
        q = Quote.objects.create(account=account)
        QuoteLine.objects.create(quote=q, description='x', unit_price=Decimal('10'))
        inv = Invoice.objects.create(account=account, project=project, quote=q, status='ISSUED')
        InvoiceLine.objects.create(invoice=inv, description='x', unit_price=Decimal('10'))
        pay = Payment.objects.create(invoice=inv, amount=Decimal('1'), money_account=cash)
        Transaction.objects.create(kind='INCOME', amount=Decimal('1'), money_account=cash, project=project, payment=pay)
        Commission.objects.create(project=project, contributor=sales, rate=Decimal('10'))
        Notification.objects.create(user=self.users[Role.CEO], title='x')
        Notification.objects.create(user=self.users[Role.CMO], title='x')

    def _list_urls(self):
        from simplecrm.urls import router
        skip = {'search'}
        return [f'/api/{prefix}/' for prefix, _, _ in router.registry if prefix not in skip]

    def test_lists_constant_queries(self):
        """Every router list route, as CEO (no scoping) and as a branch head (scoping joins). Audit B9-02."""
        self._seed(2)
        small = {}
        for role in (Role.CEO, Role.CMO):
            self.as_(role)
            for u in self._list_urls():
                with CaptureQueriesContext(connection) as ctx:
                    r = self.client.get(u)
                if r.status_code == 200:
                    small[role, u] = len(ctx.captured_queries)
        self.assertGreater(len(small), 20)
        self._seed(15)
        for (role, u), n in small.items():
            self.as_(role)
            self.assertLessEqual(self._count(u), n, f'N+1 on {u} as {role}')


class SearchDashboardTests(BizloopTestCase):
    def test_search_respects_roles(self):
        Account.objects.create(name='Zeta Foods')
        Lead.objects.create(name='Zeta lead', phone='1', owner=self.users[Role.SALES])
        self.as_(Role.SALES)
        types = {r['type'] for r in self.client.get('/api/search/?q=zeta').data['results']}
        self.assertEqual(types, {'account', 'lead'})
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/search/?q=zeta').data['results'], [])

    def test_dashboard(self):
        self.as_(Role.CEO)
        r = self.client.get('/api/dashboard/')
        self.assertEqual(r.status_code, 200)
        for key in ('counts', 'sales', 'my_tasks', 'projects', 'team_tasks', 'finance'):
            self.assertIn(key, r.data)


class CSVTests(BizloopTestCase):
    def test_export_and_import(self):
        self.as_(Role.SALES)
        Account.objects.create(name='=cmd()')
        r = self.client.get('/api/accounts/export/')
        body = b''.join(r.streaming_content).decode('utf-8-sig')
        self.assertIn("'=cmd()", body)  # formula injection neutralised
        csv_file = SimpleUploadedFile('a.csv', b'name,email,industry\nAlpha,a@x.dz,FINANCE\nBeta,,SOFTWARE\n',
                                      content_type='text/csv')
        r = self.client.post('/api/accounts/import/', {'file': csv_file}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['created'], 2)
        bad = SimpleUploadedFile('b.csv', b'name,industry\nGamma,NOT_AN_INDUSTRY\nDelta,LEGAL\n', content_type='text/csv')
        r = self.client.post('/api/accounts/import/', {'file': bad}, format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Account.objects.filter(name='Delta').exists())  # all or nothing


class DigestTests(BizloopTestCase):
    def test_digests_personal_and_global(self):
        c = self.users[Role.CONTRIBUTOR]
        Task.objects.create(title='Landing page', assignee=c, status='IN_PROGRESS', progress=70, priority='HIGH')
        Task.objects.create(title='Logo', assignee=c, status='BLOCKED', blocker='Waiting for client logo')
        n = build_digests('10:00', timezone.now() - timedelta(hours=6))
        self.assertGreaterEqual(n, 3)
        mine = Notification.objects.get(user=c, kind='DIGEST')
        self.assertIn('Landing page', mine.body)
        self.assertIn('Waiting for client logo', mine.body)
        coo = Notification.objects.get(user=self.users[Role.COO], kind='DIGEST')
        self.assertIn('Required COO Action', coo.body)
        hr = Notification.objects.get(user=self.users[Role.HR], kind='DIGEST')
        self.assertIn('Workload', hr.body)

    def test_digest_slot_runs_once(self):
        now = timezone.localtime().replace(hour=10, minute=5)
        while now.weekday() in settings.DIGEST_SKIP_WEEKDAYS:
            now += timedelta(days=1)
        Task.objects.create(title='x', assignee=self.users[Role.CONTRIBUTOR])
        first = jobs.run_digests_if_due(now)
        second = jobs.run_digests_if_due(now)
        self.assertGreater(first, 0)
        self.assertEqual(second, 0)

    @mock.patch('notifications.jobs.telegram')
    def test_outbox_sends_to_linked_users_only(self, tg):
        tg.enabled.return_value = True
        tg.escape.side_effect = lambda s: s
        tg.TelegramError = Exception
        linked = self.users[Role.CONTRIBUTOR]
        linked.profile.telegram_chat_id = '123'
        linked.profile.save()
        Notification.objects.create(user=linked, title='Hi')
        Notification.objects.create(user=self.users[Role.HR], title='Hi')
        self.assertEqual(jobs.flush_outbox(), 1)
        tg.send_message.assert_called_once()
        self.assertTrue(Notification.objects.get(user=linked).telegram_sent_at)

    def test_follow_up_reminders(self):
        a = Activity.objects.create(type='FOLLOW_UP', title='Call back', createdBy=self.users[Role.SALES],
                                    due_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(jobs.send_reminders(), 1)
        self.assertEqual(jobs.send_reminders(), 0)
        self.assertTrue(Notification.objects.filter(kind='REMINDER', link=f'/activities/{a.pk}').exists())


class VoiceTests(BizloopTestCase):
    def test_rule_extraction(self):
        self.assertEqual(extract_rules('I paid 3k for hosting from cash')['intent'], 'expense')
        self.assertEqual(extract_rules('I paid 3k for hosting from cash')['amount'], 3000.0)
        self.assertEqual(extract_rules('New lead from Instagram, a restaurant in Oran wants a landing page')['source'],
                         'instagram')
        self.assertEqual(extract_rules('Called Sarah about the quote')['contact'], 'Sarah')
        u = extract_rules('Landing page is 80 percent done')
        self.assertEqual((u['intent'], u['progress']), ('task_update', 80))

    def test_text_draft_never_saves(self):
        from finance.models import Transaction
        self.as_(Role.SALES)
        before = Transaction.objects.count()
        r = self.client.post('/api/voice/', {'text': 'I paid 4500 for hosting from cash'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['intent'], 'expense')
        self.assertEqual(r.data['fields']['amount'], '4500.00')
        self.assertEqual(r.data['matches']['money_account']['label'], 'Cash box')
        self.assertEqual(r.data['matches']['category']['label'], 'Hosting & infrastructure')
        self.assertEqual(Transaction.objects.count(), before)

    def test_money_draft_blocked_for_non_finance(self):
        self.as_(Role.CONTRIBUTOR)
        r = self.client.post('/api/voice/', {'text': 'I paid 4500 for hosting from cash'}, format='json')
        self.assertEqual(r.data['intent'], 'unknown')
        self.assertTrue(r.data['warnings'])


class ImportAndDeleteSafetyTests(BizloopTestCase):
    def test_import_only_where_offered_and_respects_branch(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.as_(Role.CONTRIBUTOR)
        f = SimpleUploadedFile('p.csv', b'name,branch\nSneaky,ENGINEERING\n', content_type='text/csv')
        self.assertIn(self.client.post('/api/projects/import/', {'file': f}, format='multipart').status_code, (403, 404, 405))
        f = SimpleUploadedFile('t.csv', b'title\nSneaky\n', content_type='text/csv')
        self.assertIn(self.client.post('/api/tasks/import/', {'file': f}, format='multipart').status_code, (403, 404, 405))
        self.as_(Role.CTO)
        f = SimpleUploadedFile('l.csv', b'name,phone,branch\nMedia lead,0550,MEDIA\n', content_type='text/csv')
        r = self.client.post('/api/leads/import/', {'file': f}, format='multipart')
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Lead.objects.filter(name='Media lead').exists())
        f = SimpleUploadedFile('l.csv', b'name,phone,branch\nEng lead,0550,ENGINEERING\n', content_type='text/csv')
        r = self.client.post('/api/leads/import/', {'file': f}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Lead.objects.get(name='Eng lead').owner, self.users[Role.CTO])

    def test_protected_delete_is_400_without_audit_entry(self):
        from core.models import AuditLog
        from sales.models import Invoice
        acc = Account.objects.create(name='Has invoices')
        Invoice.objects.create(account=acc)
        self.as_(Role.CEO)
        r = self.client.delete(f'/api/accounts/{acc.pk}/')
        self.assertEqual(r.status_code, 400)
        self.assertIn('Cannot delete', str(r.data))
        self.assertFalse(AuditLog.objects.filter(model='crmapp.account', action='delete', object_id=str(acc.pk)).exists())
        self.assertTrue(Account.objects.filter(pk=acc.pk).exists())

    def test_health_works_for_localhost_and_is_exempt_from_ssl_redirect(self):
        from django.test import override_settings
        with override_settings(SECURE_SSL_REDIRECT=True):
            r = self.client.get('/api/health/', HTTP_HOST='localhost')
            self.assertEqual(r.status_code, 200)


class VoiceDateTests(BizloopTestCase):
    def test_relative_dates_are_resolved_in_code(self):
        from datetime import timedelta
        from django.utils import timezone
        from voice.engine import _apply_relative_dates, relative_date
        today = timezone.localdate()
        self.assertEqual(relative_date('follow up tomorrow'), today + timedelta(days=1))
        fri = relative_date('by Friday')
        self.assertEqual(fri.weekday(), 4)
        self.assertTrue(1 <= (fri - today).days <= 7)
        d = _apply_relative_dates('Called Sarah, follow up tomorrow at 10', {'intent': 'activity', 'due': '2030-01-01T09:00'})
        self.assertEqual(d['due'], (today + timedelta(days=1)).isoformat() + 'T09:00')
        d = _apply_relative_dates('call back tomorrow at 3pm', {'intent': 'activity'})
        self.assertEqual(d['due'], (today + timedelta(days=1)).isoformat() + 'T15:00')


class VoiceMoneyDateTests(BizloopTestCase):
    def test_money_defaults_to_today_unless_a_date_is_said(self):
        from datetime import timedelta
        from django.utils import timezone
        from voice.engine import _apply_relative_dates
        today = timezone.localdate()
        d = _apply_relative_dates('I paid 3k for hosting from cash', {'intent': 'expense', 'date': '2030-05-05'})
        self.assertEqual(d['date'], today.isoformat())
        d = _apply_relative_dates('I paid 3k for hosting yesterday', {'intent': 'expense', 'date': '2030-05-05'})
        self.assertEqual(d['date'], (today - timedelta(days=1)).isoformat())
        d = _apply_relative_dates('I paid 3k on 2026-10-02', {'intent': 'expense', 'date': '2026-10-02'})
        self.assertEqual(d['date'], '2026-10-02')
