from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from core.formatting import to_cents
from core.models import Branch

User = settings.AUTH_USER_MODEL
MONEY = dict(max_digits=14, decimal_places=2)
ZERO = Decimal('0.00')


class LeadSource(models.TextChoices):
    INSTAGRAM = 'INSTAGRAM', 'Instagram'
    TIKTOK = 'TIKTOK', 'TikTok'
    WHATSAPP = 'WHATSAPP', 'WhatsApp'
    FACEBOOK = 'FACEBOOK', 'Facebook'
    LANDING_PAGE = 'LANDING_PAGE', 'Landing page form'
    REFERRAL = 'REFERRAL', 'Referral'
    LINKEDIN = 'LINKEDIN', 'LinkedIn'
    EVENT = 'EVENT', 'Event'
    OTHER = 'OTHER', 'Other'


class Campaign(models.Model):
    name = models.CharField(max_length=120)
    channel = models.CharField(max_length=20, choices=LeadSource.choices, default=LeadSource.INSTAGRAM)
    description = models.TextField(blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = 'NEW', 'New'
        CONTACTED = 'CONTACTED', 'Contacted'
        QUALIFIED = 'QUALIFIED', 'Qualified'
        CONVERTED = 'CONVERTED', 'Converted'
        DISQUALIFIED = 'DISQUALIFIED', 'Disqualified'

    name = models.CharField(max_length=160, db_index=True)
    company = models.CharField(max_length=160, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    handle = models.CharField(max_length=120, blank=True, help_text='Instagram / TikTok handle')
    source = models.CharField(max_length=20, choices=LeadSource.choices, default=LeadSource.INSTAGRAM,
                              db_index=True)
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name='leads')
    interest = models.ForeignKey('Service', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.ENGINEERING, db_index=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.NEW, db_index=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_leads')
    notes = models.TextField(blank=True)
    disqualify_reason = models.CharField(max_length=200, blank=True)
    next_follow_up = models.DateTimeField(null=True, blank=True)
    contact = models.ForeignKey('crmapp.Contact', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    account = models.ForeignKey('crmapp.Account', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Deal(models.Model):
    class Stage(models.TextChoices):
        NEW = 'NEW', 'New inquiry'
        CONTACTED = 'CONTACTED', 'Contacted'
        BRIEF = 'BRIEF', 'Brief received'
        QUOTE_SENT = 'QUOTE_SENT', 'Quote sent'
        NEGOTIATION = 'NEGOTIATION', 'Negotiation'
        WON = 'WON', 'Won'
        LOST = 'LOST', 'Lost'

    STAGE_PROBABILITY = {'NEW': 10, 'CONTACTED': 20, 'BRIEF': 40, 'QUOTE_SENT': 60, 'NEGOTIATION': 80,
                         'WON': 100, 'LOST': 0}
    OPEN_STAGES = ['NEW', 'CONTACTED', 'BRIEF', 'QUOTE_SENT', 'NEGOTIATION']

    title = models.CharField(max_length=200, db_index=True)
    account = models.ForeignKey('crmapp.Account', null=True, blank=True, on_delete=models.SET_NULL, related_name='deals')
    contact = models.ForeignKey('crmapp.Contact', null=True, blank=True, on_delete=models.SET_NULL, related_name='deals')
    lead = models.ForeignKey(Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name='deals')
    campaign = models.ForeignKey(Campaign, null=True, blank=True, on_delete=models.SET_NULL, related_name='deals')
    source = models.CharField(max_length=20, choices=LeadSource.choices, blank=True)
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.ENGINEERING, db_index=True)
    owner = models.ForeignKey(User, on_delete=models.PROTECT, related_name='owned_deals')
    value = models.DecimalField(**MONEY, default=ZERO, validators=[MinValueValidator(ZERO)])
    stage = models.CharField(max_length=15, choices=Stage.choices, default=Stage.NEW, db_index=True)
    position = models.PositiveIntegerField(default=0)
    expected_close = models.DateField(null=True, blank=True)
    lost_reason = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['position', '-created_at']
        indexes = [models.Index(fields=['stage', 'branch'])]

    def __str__(self):
        return self.title

    @property
    def probability(self):
        return self.STAGE_PROBABILITY.get(self.stage, 0)

    def save(self, *args, **kwargs):
        if self.stage in (self.Stage.WON, self.Stage.LOST):
            self.closed_at = self.closed_at or timezone.now()
        else:
            self.closed_at = None
        super().save(*args, **kwargs)


class Service(models.Model):
    name = models.CharField(max_length=160)
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.ENGINEERING)
    description = models.TextField(blank=True)
    unit_price = models.DecimalField(**MONEY, validators=[MinValueValidator(ZERO)])
    unit = models.CharField(max_length=30, default='unit')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['branch', 'name']

    def __str__(self):
        return self.name


class DocumentBase(models.Model):
    """Shared fields for quotes and invoices."""
    # Empty (NULL) while an invoice is a draft; assigned by sales.numbering (audit B4-05).
    number = models.CharField(max_length=30, unique=True, null=True, blank=True)
    account = models.ForeignKey('crmapp.Account', on_delete=models.PROTECT, related_name='+')
    contact = models.ForeignKey('crmapp.Contact', null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    deal = models.ForeignKey(Deal, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    issue_date = models.DateField(default=timezone.localdate)
    discount = models.DecimalField(**MONEY, default=ZERO, validators=[MinValueValidator(ZERO)])
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO,
                                   help_text='Percent, e.g. 19.00 for 19% VAT')
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(**MONEY, default=ZERO, editable=False)
    total = models.DecimalField(**MONEY, default=ZERO, editable=False)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    SERIES = None          # counter key in DocumentCounter
    PREFIX_SETTING = None  # CompanySettings field holding the printed prefix

    class Meta:
        abstract = True
        ordering = ['-issue_date', '-id']

    def __str__(self):
        return self.number or f'Draft #{self.pk}'

    def needs_number(self):
        return True

    @property
    def tax_amount(self):
        return self.total - max(self.subtotal - self.discount, ZERO)

    def recalculate(self, save=True):
        # Each line is rounded first, so the printed lines always add up to the subtotal (audit B4-14).
        self.subtotal, _, self.total = document_totals(self.lines.all(), self.discount, self.tax_rate)
        if save:
            type(self).objects.filter(pk=self.pk).update(subtotal=self.subtotal, total=self.total)

    def save(self, *args, **kwargs):
        if not self.number and self.needs_number():
            from core.models import CompanySettings

            from .numbering import allocate
            with transaction.atomic():
                prefix = getattr(CompanySettings.load(), self.PREFIX_SETTING)
                year = (self.issue_date or timezone.localdate()).year
                self.number = allocate(type(self), self.SERIES, prefix, year)
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)


def document_totals(lines, discount, tax_rate):
    """(subtotal, tax, total) from rounded line amounts; the one place document money is computed."""
    subtotal = sum((to_cents(l.quantity * l.unit_price) for l in lines), ZERO)
    taxable = max(subtotal - (discount or ZERO), ZERO)
    tax = to_cents(taxable * (tax_rate or ZERO) / Decimal(100))
    return subtotal, tax, taxable + tax


class LineBase(models.Model):
    service = models.ForeignKey(Service, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('1'),
                                   validators=[MinValueValidator(Decimal('0.01'))])
    unit_price = models.DecimalField(**MONEY, validators=[MinValueValidator(ZERO)])
    position = models.PositiveIntegerField(default=0)

    class Meta:
        abstract = True
        ordering = ['position', 'id']

    @property
    def amount(self):
        return to_cents(self.quantity * self.unit_price)


class Quote(DocumentBase):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        SENT = 'SENT', 'Sent'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        REJECTED = 'REJECTED', 'Rejected'
        EXPIRED = 'EXPIRED', 'Expired'

    SERIES = 'quote'
    PREFIX_SETTING = 'quote_prefix'
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    valid_until = models.DateField(null=True, blank=True)

    class Meta(DocumentBase.Meta):
        pass


class QuoteLine(LineBase):
    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name='lines')


class Invoice(DocumentBase):
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        ISSUED = 'ISSUED', 'Issued'
        PARTIAL = 'PARTIAL', 'Partially paid'
        PAID = 'PAID', 'Paid'
        CREDITED = 'CREDITED', 'Credited'
        VOID = 'VOID', 'Void'

    OPEN = ['ISSUED', 'PARTIAL']  # statuses that still expect money

    SERIES = 'invoice'
    PREFIX_SETTING = 'invoice_prefix'
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    quote = models.ForeignKey(Quote, null=True, blank=True, on_delete=models.SET_NULL, related_name='invoices')
    project = models.ForeignKey('delivery.Project', null=True, blank=True, on_delete=models.SET_NULL,
                                related_name='invoices')
    due_date = models.DateField(null=True, blank=True)
    # Cash kept from the client: live payments minus refunds.
    amount_paid = models.DecimalField(**MONEY, default=ZERO, editable=False)
    # Total of issued credit notes (audit B4-06); the client owes total - amount_credited.
    amount_credited = models.DecimalField(**MONEY, default=ZERO, editable=False)
    # Seller and buyer identity frozen at issue, so a reprint matches what the client received.
    seller = models.JSONField(default=dict, blank=True, editable=False)
    buyer = models.JSONField(default=dict, blank=True, editable=False)

    class Meta(DocumentBase.Meta):
        pass

    def needs_number(self):
        return self.status != self.Status.DRAFT

    @property
    def net_total(self):
        return max(self.total - self.amount_credited, ZERO)

    @property
    def balance_due(self):
        return max(self.net_total - self.amount_paid, ZERO)

    @property
    def days_overdue(self):
        """Days past the due date while money is still expected; 0 otherwise (audit UI baseline: overdue cue)."""
        if self.status in self.OPEN and self.due_date:
            return max((timezone.localdate() - self.due_date).days, 0)
        return 0

    @classmethod
    def overdue_q(cls, today=None):
        """The one definition of overdue: money still expected and the due date is before today."""
        return Q(status__in=cls.OPEN, due_date__lt=today or timezone.localdate())

    @property
    def refundable(self):
        """Money received beyond what is still owed after credit notes."""
        return max(self.amount_paid - self.net_total, ZERO)

    def refresh_payment_status(self):
        paid = self.payments.filter(voided=False).aggregate(s=Sum('amount'))['s'] or ZERO
        refunded = self.refunds.filter(voided=False).aggregate(s=Sum('amount'))['s'] or ZERO
        credited = (self.credit_notes.filter(status=CreditNote.Status.ISSUED).aggregate(s=Sum('total'))['s']
                    or ZERO)
        self.amount_paid = paid - refunded
        self.amount_credited = credited
        net = self.net_total
        if self.status not in (self.Status.VOID, self.Status.DRAFT):
            if net <= ZERO and self.amount_paid <= ZERO:
                self.status = self.Status.CREDITED
            elif self.amount_paid <= ZERO:
                self.status = self.Status.ISSUED
            elif self.amount_paid < net:
                self.status = self.Status.PARTIAL
            else:
                self.status = self.Status.PAID
        type(self).objects.filter(pk=self.pk).update(amount_paid=self.amount_paid, amount_credited=credited,
                                                     status=self.status)


class InvoiceLine(LineBase):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = 'CASH', 'Cash'
        BANK_TRANSFER = 'BANK_TRANSFER', 'Bank transfer'
        CCP = 'CCP', 'CCP / BaridiMob'
        CHEQUE = 'CHEQUE', 'Cheque'
        CARD = 'CARD', 'Card'
        OTHER = 'OTHER', 'Other'

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='payments')
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal('0.01'))])
    date = models.DateField(default=timezone.localdate)
    method = models.CharField(max_length=15, choices=Method.choices, default=Method.CASH)
    money_account = models.ForeignKey('finance.MoneyAccount', on_delete=models.PROTECT, related_name='payments')
    reference = models.CharField(max_length=120, blank=True)
    voided = models.BooleanField(default=False)
    void_reason = models.CharField(max_length=200, blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.amount} DA → {self.invoice}'


class DocumentCounter(models.Model):
    """Last number used per document series and year. Rows are locked while a number is taken."""
    series = models.CharField(max_length=20)
    year = models.PositiveSmallIntegerField()
    last = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['series', 'year'], name='uniq_counter_series_year')]

    def __str__(self):
        return f'{self.series} {self.year}: {self.last}'


class CreditNote(DocumentBase):
    """Corrects an issued invoice without editing it (audit B4-06). Own number series, set at issue."""
    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        ISSUED = 'ISSUED', 'Issued'

    SERIES = 'credit_note'
    PREFIX_SETTING = 'credit_note_prefix'
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='credit_notes')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    reason = models.CharField(max_length=255)

    class Meta(DocumentBase.Meta):
        pass

    def needs_number(self):
        return self.status != self.Status.DRAFT


class CreditNoteLine(LineBase):
    credit_note = models.ForeignKey(CreditNote, on_delete=models.CASCADE, related_name='lines')


class Refund(models.Model):
    """Money paid back to a client after a credit note; recorded as an outgoing transaction."""
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name='refunds')
    credit_note = models.ForeignKey(CreditNote, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name='refunds')
    amount = models.DecimalField(**MONEY, validators=[MinValueValidator(Decimal('0.01'))])
    date = models.DateField(default=timezone.localdate)
    method = models.CharField(max_length=15, choices=Payment.Method.choices, default=Payment.Method.BANK_TRANSFER)
    money_account = models.ForeignKey('finance.MoneyAccount', on_delete=models.PROTECT, related_name='refunds')
    reference = models.CharField(max_length=120, blank=True)
    voided = models.BooleanField(default=False)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'Refund {self.amount} DA → {self.invoice}'
