"""Phase 1.8: the scheduler proposes recurring expenses; nothing is posted as paid without a click (B5-05)."""
from datetime import date
from decimal import Decimal

from core.audit import AuditLog
from core.models import Role
from finance.models import Category, MoneyAccount, RecurringExpense, RecurringProposal, Transaction
from notifications.jobs import daily_finance
from notifications.models import Notification

from .base import BizloopTestCase


class RecurringProposalTests(BizloopTestCase):
    def setUp(self):
        self.bank = MoneyAccount.objects.get(name='Bank account')
        self.cash = MoneyAccount.objects.get(name='Cash box')
        cat = Category.objects.create(name='Hosting', kind='EXPENSE')
        self.rec = RecurringExpense.objects.create(name='VPS', amount=Decimal('4500'), category=cat,
                                                   money_account=self.bank, next_date=date.today())

    def test_scheduler_posts_nothing_and_notifies_finance(self):
        self.assertEqual(daily_finance(), 1)
        self.assertFalse(Transaction.objects.filter(recurring=self.rec).exists())
        self.assertEqual(RecurringProposal.objects.get().status, 'PENDING')
        ceo = self.users[Role.CEO]
        self.assertTrue(Notification.objects.filter(user=ceo, title='Recurring expenses to confirm').exists())
        self.assertFalse(Notification.objects.filter(user=self.users[Role.CONTRIBUTOR],
                                                     title='Recurring expenses to confirm').exists())

    def test_confirm_posts_once_with_author_and_audit(self):
        daily_finance()
        p = RecurringProposal.objects.get()
        self.as_(Role.SALES)
        r = self.client.post(f'/api/finance/recurring-proposals/{p.pk}/confirm/',
                             {'amount': '4700.00', 'money_account': self.cash.pk})
        self.assertEqual(r.status_code, 200, r.data)
        tx = Transaction.objects.get(recurring=self.rec)
        self.assertEqual((tx.amount, tx.money_account_id, tx.created_by_id),
                         (Decimal('4700.00'), self.cash.pk, self.users[Role.SALES].pk))
        self.assertTrue(AuditLog.objects.filter(object_id=str(tx.pk), action=AuditLog.Action.CREATE).exists())
        self.assertEqual(self.client.post(f'/api/finance/recurring-proposals/{p.pk}/confirm/').status_code, 400)
        self.assertEqual(Transaction.objects.filter(recurring=self.rec).count(), 1)

    def test_skip_needs_reason_and_posts_nothing(self):
        daily_finance()
        p = RecurringProposal.objects.get()
        self.as_(Role.CEO)
        self.assertEqual(self.client.post(f'/api/finance/recurring-proposals/{p.pk}/skip/').status_code, 400)
        r = self.client.post(f'/api/finance/recurring-proposals/{p.pk}/skip/', {'reason': 'Not charged this month'})
        self.assertEqual((r.status_code, r.data['status']), (200, 'SKIPPED'))
        self.assertFalse(Transaction.objects.filter(recurring=self.rec).exists())

    def test_only_finance_sees_or_confirms(self):
        daily_finance()
        p = RecurringProposal.objects.get()
        self.as_(Role.CONTRIBUTOR)
        self.assertEqual(self.client.get('/api/finance/recurring-proposals/').status_code, 403)
        self.assertEqual(self.client.post(f'/api/finance/recurring-proposals/{p.pk}/confirm/').status_code, 403)
