import re
import uuid

from django.conf import settings
from django.db import models

from core.models import Role


class EmailAddress(models.Model):
    """A bizloop.consulting address this CRM sends/receives as (e.g. sales@bizloop.consulting).

    There is no external mailbox — this row is just a routing rule: who may see mail sent to
    or from this address. `role` grants access to everyone with that role (plus CEO/HR, who
    always see everything); `owner` additionally grants access to one specific user, so an
    alias can belong to a person rather than a whole role.
    """

    address = models.EmailField(unique=True)
    label = models.CharField(max_length=80, blank=True, default='')
    role = models.CharField(max_length=20, choices=Role.choices, blank=True, default='')
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='owned_email_addresses',
                              on_delete=models.SET_NULL, null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['address']

    def __str__(self):
        return self.label or self.address


class EmailThread(models.Model):
    address = models.ForeignKey(EmailAddress, related_name='threads', on_delete=models.CASCADE)
    subject = models.CharField(max_length=255, blank=True, default='')
    # Subject without Re:/Fwd:/TR: prefixes, lowercased: how a reply finds its thread when headers don't match.
    subject_key = models.CharField(max_length=255, blank=True, default='', db_index=True)
    contact = models.ForeignKey('crmapp.Contact', related_name='email_threads', on_delete=models.SET_NULL,
                                null=True, blank=True)
    account = models.ForeignKey('crmapp.Account', related_name='email_threads', on_delete=models.SET_NULL,
                                null=True, blank=True)
    class Folder(models.TextChoices):
        INBOX = 'INBOX', 'Inbox'
        ARCHIVE = 'ARCHIVE', 'Archive'
        TRASH = 'TRASH', 'Trash'

    last_message_at = models.DateTimeField(db_index=True)
    # Flags are per thread, not per user: an address like sales@ is a shared mailbox.
    folder = models.CharField(max_length=8, choices=Folder.choices, default=Folder.INBOX, db_index=True)
    is_read = models.BooleanField(default=True)
    is_starred = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-last_message_at']
        indexes = [models.Index(fields=['address', '-last_message_at']),
                   models.Index(fields=['folder', 'is_read'])]

    def __str__(self):
        return self.subject or f'Thread #{self.pk}'

    def save(self, *args, **kwargs):
        self.subject_key = normalize_subject(self.subject)
        super().save(*args, **kwargs)


SUBJECT_PREFIX = re.compile(r'^\s*((re|fwd?|tr|aw|wg|rv|sv|antw)\s*(\[\d+\])?\s*:\s*)+', re.IGNORECASE)


def normalize_subject(subject):
    return SUBJECT_PREFIX.sub('', subject or '').strip().lower()[:255]


class EmailMessage(models.Model):
    class Direction(models.TextChoices):
        IN = 'IN', 'Received'
        OUT = 'OUT', 'Sent'

    thread = models.ForeignKey(EmailThread, related_name='messages', on_delete=models.CASCADE)
    direction = models.CharField(max_length=3, choices=Direction.choices)
    from_address = models.EmailField()
    from_name = models.CharField(max_length=200, blank=True, default='')
    to_addresses = models.JSONField(default=list, blank=True)
    cc_addresses = models.JSONField(default=list, blank=True)
    bcc_addresses = models.JSONField(default=list, blank=True)
    subject = models.CharField(max_length=255, blank=True, default='')
    body = models.TextField(blank=True, default='')
    # Untrusted HTML from the sender: the web app only ever renders it in a script-less sandboxed iframe.
    body_html = models.TextField(blank=True, default='')
    resend_message_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    message_id_header = models.CharField(max_length=255, blank=True, default='')
    in_reply_to_header = models.CharField(max_length=255, blank=True, default='')
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='sent_emails', on_delete=models.SET_NULL,
                                null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.direction} {self.from_address} — {self.subject}'[:80]


def attachment_path(instance, filename):
    # Random folder: names are never guessable, and files are served only through the permission-checked API.
    return f'email/{uuid.uuid4().hex}/{filename}'


class EmailAttachment(models.Model):
    message = models.ForeignKey(EmailMessage, related_name='attachments', on_delete=models.CASCADE)
    file = models.FileField(upload_to=attachment_path, max_length=255)
    filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True, default='')
    size = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.filename


class EmailTemplate(models.Model):
    """Reusable subject/body shared across the team (e.g. 'Quote follow-up')."""

    name = models.CharField(max_length=120, unique=True)
    subject = models.CharField(max_length=255, blank=True, default='')
    body = models.TextField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='email_templates',
                                   on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name
