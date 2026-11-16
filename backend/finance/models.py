from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Case, DecimalField, F, Q, Sum, Value, When
from django.utils import timezone

from core.models import Branch

User = settings.AUTH_USER_MODEL

RECEIPT_TYPES = {  # extension stored -> leading bytes (audit B5-10: the type is read from the file, not its name)
    'pdf': (b'%PDF-',),
    'png': (b'\x89PNG\r\n\x1a\n',),
    'jpg': (b'\xff\xd8\xff',),
    'webp': (b'RIFF',),  # plus b'WEBP' at offset 8, checked in receipt_kind
}


def receipt_kind(head):
    """The receipt extension matching the first bytes of the file, or None."""
    for ext, magics in RECEIPT_TYPES.items():
        if head.startswith(magics) and (ext != 'webp' or head[8:12] == b'WEBP'):
            return ext
    return None


def receipt_path(instance, filename):
    """receipts/YYYY/MM/<random>.<ext>: not guessable, and no client-chosen (e.g. Arabic) characters on disk."""
    import uuid
    ext = getattr(instance, '_receipt_ext', None) or filename.rsplit('.', 1)[-1].lower()[:5]
    return timezone.now().strftime(f'receipts/%Y/%m/{uuid.uuid4().hex}.{ext}')
MONEY = dict(max_digits=14, decimal_places=2)
ZERO = Decimal('0.00')


class MoneyAccount(models.Model):
    class Kind(models.TextChoices):
        BANK = 'BANK', 'Bank account'
        CCP = 'CCP', 'CCP / BaridiMob'
        CASH = 'CASH', 'Cash'
        WALLET = 'WALLET', 'Partner wallet'
        OTHER = 'OTHER', 'Other'

    name = models.CharField(max_length=120, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CASH)
    opening_balance = models.DecimalField(**MONEY, default=ZERO)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Category(models.Model):
    class Kind(models.TextChoices):
        INCOME = 'INCOME', 'Income'
        EXPENSE = 'EXPENSE', 'Expense'

    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.EXPENSE)
    is_acquisition = models.BooleanField(default=False, help_text='Counts as customer acquisition cost (ads, UGC)')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['kind', 'name']
        unique_together = [('name', 'kind')]
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class Transaction(models.Model):
    class Kind(models.TextChoices):
        INCOME = 'INCOME', 'Income'
        EXPENSE = 'EXPENSE', 'Expense'
        CAPITAL_IN = 'CAPITAL_IN', 'Capital contribution'
        CAPITAL_OUT = 'CAPITAL_OUT', 'Capital withdrawal'
        TRANSFER_IN = 'TRANSFER_IN', 'Transfer in'
        TRANSFER_OUT = 'TRANSFER_OUT', 'Transfer out'

    INFLOW = ['INCOME', 'CAPITAL_IN', 'TRANSFER_IN']
    OUTFLOW = ['EXPENSE', 'CAPITAL_OUT', 'TRANSFER_OUT']

    kind = models.CharField(max_length=12, choices=Kind.choices, db_index=True)
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal('0.01'))])
    date = models.DateField(default=timezone.localdate, db_index=True)
    money_account = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name='transactions')
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.PROTECT, related_name='transactions')
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.GENERAL, db_index=True)
    project = models.ForeignKey('delivery.Project', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='transactions')
    campaign = models.ForeignKey('sales.Campaign', null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name='transactions')
    payment = models.OneToOneField('sales.Payment', null=True, blank=True, on_delete=models.PROTECT,
                                   related_name='transaction')
    # A commission is paid in several payouts as the client pays (audit B5-03): one transaction per payout.
    commission = models.ForeignKey('Commission', null=True, blank=True, on_delete=models.PROTECT,
                                   related_name='transactions')
    commission_payout = models.OneToOneField('CommissionPayout', null=True, blank=True, on_delete=models.PROTECT,
                                             related_name='transaction')
    refund = models.OneToOneField('sales.Refund', null=True, blank=True, on_delete=models.PROTECT,
                                  related_name='transaction')
    recurring = models.ForeignKey('RecurringExpense', null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name='transactions')
    transfer_pair = models.OneToOneField('self', null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    partner = models.CharField(max_length=120, blank=True, help_text='Partner/founder for capital movements')
    description = models.CharField(max_length=255, blank=True)
    receipt = models.FileField(upload_to=receipt_path, null=True, blank=True)
    voided = models.BooleanField(default=False, db_index=True)
    void_reason = models.CharField(max_length=200, blank=True)
    voice_transcript = models.TextField(blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']
        indexes = [models.Index(fields=['date', 'kind', 'voided'])]

    def __str__(self):
        return f'{self.get_kind_display()} {self.amount} DA'

    @property
    def signed_amount(self):
        return self.amount if self.kind in self.INFLOW else -self.amount


def signed_sum_expression():
    return Sum(Case(
        When(kind__in=Transaction.INFLOW, then=F('amount')),
        default=-F('amount'),
        output_field=DecimalField(**MONEY),
    ))


def account_balances():
    """Return {account_id: balance} for all accounts with one query."""
    rows = (MoneyAccount.objects.annotate(
        moved=Sum(Case(
            When(Q(transactions__voided=False) & Q(transactions__kind__in=Transaction.INFLOW),
                 then=F('transactions__amount')),
            When(Q(transactions__voided=False) & Q(transactions__kind__in=Transaction.OUTFLOW),
                 then=-F('transactions__amount')),
            default=Value(ZERO), output_field=DecimalField(**MONEY))))
        .values('id', 'opening_balance', 'moved'))
    return {r['id']: (r['opening_balance'] or ZERO) + (r['moved'] or ZERO) for r in rows}


class RecurringExpense(models.Model):
    class Frequency(models.TextChoices):
        WEEKLY = 'WEEKLY', 'Weekly'
        MONTHLY = 'MONTHLY', 'Monthly'
        YEARLY = 'YEARLY', 'Yearly'

    name = models.CharField(max_length=120)
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal('0.01'))])
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='+')
    money_account = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name='+')
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.GENERAL)
    frequency = models.CharField(max_length=8, choices=Frequency.choices, default=Frequency.MONTHLY)
    next_date = models.DateField()
    day_of_month = models.PositiveSmallIntegerField(null=True, blank=True, editable=False,
                                                    help_text='Anchor day so month-end dates do not drift')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['next_date']

    def save(self, *args, **kwargs):
        if not self.day_of_month:
            self.day_of_month = self.next_date.day
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def advance(self):
        d = self.next_date
        if self.frequency == self.Frequency.WEEKLY:
            from datetime import timedelta
            self.next_date = d + timedelta(days=7)
        elif self.frequency == self.Frequency.YEARLY:
            self.next_date = _safe_date(d.year + 1, d.month, self.day_of_month or d.day)
        else:
            year, month = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
            self.next_date = _safe_date(year, month, self.day_of_month or d.day)


class RecurringProposal(models.Model):
    """A recurring expense that fell due: nothing is posted until someone confirms it was paid (audit B5-05)."""
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'To confirm'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        SKIPPED = 'SKIPPED', 'Skipped'

    recurring = models.ForeignKey(RecurringExpense, on_delete=models.CASCADE, related_name='proposals')
    due_date = models.DateField()
    amount = models.DecimalField(**MONEY)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    transaction = models.OneToOneField('Transaction', null=True, blank=True, on_delete=models.PROTECT,
                                       related_name='recurring_proposal')
    skipped_periods = models.PositiveSmallIntegerField(default=0, help_text='Older missed periods not proposed')
    decided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-due_date', '-id']
        constraints = [models.UniqueConstraint(fields=['recurring', 'due_date'], name='uniq_recurring_period')]

    def __str__(self):
        return f'{self.recurring} · {self.due_date}'


def _safe_date(year, month, day):
    import calendar
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


class Budget(models.Model):
    category = models.OneToOneField(Category, on_delete=models.CASCADE, related_name='budget')
    monthly_limit = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal('0.01'))])
    alert_percent = models.PositiveSmallIntegerField(default=80)

    def __str__(self):
        return f'{self.category} ≤ {self.monthly_limit} DA/month'


class Commission(models.Model):
    class Basis(models.TextChoices):
        PERCENT_REVENUE = 'PERCENT_REVENUE', '% of project revenue'
        PERCENT_MARGIN = 'PERCENT_MARGIN', '% of project margin'
        FIXED = 'FIXED', 'Fixed amount'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        APPROVED = 'APPROVED', 'Approved'
        PAID = 'PAID', 'Paid'
        CANCELLED = 'CANCELLED', 'Cancelled'

    project = models.ForeignKey('delivery.Project', on_delete=models.PROTECT, related_name='commissions')
    contributor = models.ForeignKey(User, on_delete=models.PROTECT, related_name='commissions')
    role_description = models.CharField(max_length=120, blank=True)
    basis = models.CharField(max_length=16, choices=Basis.choices, default=Basis.PERCENT_REVENUE)
    rate = models.DecimalField(max_digits=6, decimal_places=2, default=ZERO, help_text='Percent for % bases')
    fixed_amount = models.DecimalField(**MONEY, default=ZERO)
    amount = models.DecimalField(**MONEY, default=ZERO, editable=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    paid_at = models.DateField(null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.contributor} · {self.project}'


class CommissionPayout(models.Model):
    """One payment to a contributor against an approved commission (audit B5-03). Reversed, never deleted (B5-04)."""
    commission = models.ForeignKey(Commission, on_delete=models.PROTECT, related_name='payouts')
    amount = models.DecimalField(**MONEY)
    date = models.DateField(default=timezone.localdate)
    money_account = models.ForeignKey(MoneyAccount, on_delete=models.PROTECT, related_name='+')
    paid_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=200, blank=True)
    voided_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    voided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date', 'id']
