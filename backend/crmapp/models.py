from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

INDCHOICES = (
    ('FINANCE', 'FINANCE'),
    ('HEALTHCARE', 'HEALTHCARE'),
    ('INSURANCE', 'INSURANCE'),
    ('LEGAL', 'LEGAL'),
    ('MANUFACTURING', 'MANUFACTURING'),
    ('PUBLISHING', 'PUBLISHING'),
    ('REAL ESTATE', 'REAL ESTATE'),
    ('SOFTWARE', 'SOFTWARE'),
    ('TECHNOLOGY', 'TECHNOLOGY'),
    ('RETAIL', 'RETAIL'),
    ('FOOD & RESTAURANTS', 'FOOD & RESTAURANTS'),
    ('EDUCATION', 'EDUCATION'),
    ('HOSPITALITY & TRAVEL', 'HOSPITALITY & TRAVEL'),
    ('LOGISTICS', 'LOGISTICS'),
    ('GOVERNMENT & NGO', 'GOVERNMENT & NGO'),
    ('OTHER', 'OTHER'),
)


class Account(models.Model):
    name = models.CharField("Name of Account", max_length=120, db_index=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=30, blank=True, null=True)
    industry = models.CharField("Industry Type", max_length=40, choices=INDCHOICES, blank=True, null=True)
    website = models.URLField("Website", blank=True, null=True)
    address = models.CharField(max_length=255, blank=True, default='')
    city = models.CharField(max_length=80, blank=True, default='')
    # Buyer identity printed on quotes and invoices (audit B3-01, F4-06).
    legal_name = models.CharField(max_length=200, blank=True, default='',
                                  help_text='Raison sociale, if different from the name')
    nif = models.CharField('NIF', max_length=30, blank=True, default='')
    nis = models.CharField('NIS', max_length=30, blank=True, default='')
    rc = models.CharField('RC', max_length=40, blank=True, default='')
    ai = models.CharField("Article d'imposition", max_length=30, blank=True, default='')
    billing_address = models.TextField(blank=True, default='', help_text='Leave empty to use the address')
    description = models.TextField(blank=True, null=True)
    owner = models.ForeignKey(User, related_name='owned_accounts', on_delete=models.SET_NULL, null=True,
                              blank=True)
    createdBy = models.ForeignKey(User, related_name='account_created_by', on_delete=models.SET_NULL,
                                  null=True, blank=True)
    createdAt = models.DateTimeField("Created At", auto_now_add=True, db_index=True)
    updatedAt = models.DateTimeField(auto_now=True)
    isActive = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['-createdAt']

    def __str__(self):
        return self.name


class ContactSource(models.Model):
    status = models.CharField("Contact Source", max_length=40)

    class Meta:
        ordering = ['status']

    def __str__(self):
        return self.status


class ContactStatus(models.Model):
    status = models.CharField("Contact Status", max_length=40)

    class Meta:
        ordering = ['status']

    def __str__(self):
        return self.status


class Contact(models.Model):
    first_name = models.CharField("First name", max_length=255, blank=True, null=True)
    last_name = models.CharField("Last name", max_length=255, blank=True, null=True)
    job_title = models.CharField(max_length=120, blank=True, default='')
    account = models.ForeignKey(Account, related_name='lead_account_contacts', on_delete=models.SET_NULL,
                                blank=True, null=True)
    email = models.EmailField(blank=True, default='', db_index=True)
    phone = models.CharField(max_length=30, blank=True, null=True)
    whatsapp = models.CharField(max_length=30, blank=True, default='')
    instagram = models.CharField(max_length=80, blank=True, default='')
    address = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    source = models.ForeignKey(ContactSource, on_delete=models.SET_NULL, null=True, blank=True)
    status = models.ForeignKey(ContactStatus, on_delete=models.SET_NULL, null=True, blank=True)
    owner = models.ForeignKey(User, related_name='owned_contacts', on_delete=models.SET_NULL, null=True,
                              blank=True)
    createdBy = models.ForeignKey(User, related_name='contact_created_by', on_delete=models.SET_NULL,
                                  null=True, blank=True)
    createdAt = models.DateTimeField("Created At", auto_now_add=True, blank=True, db_index=True)
    updatedAt = models.DateTimeField(auto_now=True)
    isActive = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['-createdAt']

    @property
    def full_name(self):
        return ' '.join(p for p in [self.first_name, self.last_name] if p).strip()

    def __str__(self):
        return self.full_name or self.email or f'Contact #{self.pk}'


class ActivityStatus(models.Model):
    status = models.CharField("Activity Status", max_length=40)

    class Meta:
        ordering = ['status']

    def __str__(self):
        return self.status


class Activity(models.Model):
    class Type(models.TextChoices):
        CALL = 'CALL', 'Call'
        EMAIL = 'EMAIL', 'Email'
        MEETING = 'MEETING', 'Meeting'
        NOTE = 'NOTE', 'Note'
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        FOLLOW_UP = 'FOLLOW_UP', 'Follow-up'

    type = models.CharField(max_length=12, choices=Type.choices, default=Type.NOTE, db_index=True)
    title = models.CharField(max_length=200, blank=True, default='')
    description = models.TextField(blank=True, null=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True,
                                  help_text='Set for follow-up reminders')
    is_done = models.BooleanField(default=False)
    reminder_sent = models.BooleanField(default=False)
    status = models.ForeignKey(ActivityStatus, on_delete=models.SET_NULL, null=True, blank=True)
    contact = models.ForeignKey(Contact, on_delete=models.SET_NULL, blank=True, null=True)
    account = models.ForeignKey(Account, on_delete=models.SET_NULL, blank=True, null=True,
                                related_name='activities')
    deal = models.ForeignKey('sales.Deal', on_delete=models.SET_NULL, blank=True, null=True,
                             related_name='activities')
    lead = models.ForeignKey('sales.Lead', on_delete=models.SET_NULL, blank=True, null=True,
                             related_name='activities')
    createdBy = models.ForeignKey(User, related_name='activities_created', on_delete=models.SET_NULL,
                                  null=True, blank=True)
    createdAt = models.DateTimeField("Created At", auto_now_add=True)

    class Meta:
        ordering = ['-occurred_at']

    def save(self, *args, **kwargs):
        if self.contact_id and not self.account_id:
            self.account_id = Contact.objects.filter(pk=self.contact_id).values_list('account_id', flat=True).first()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title or (self.description or '')[:60] or f'{self.get_type_display()} #{self.pk}'
