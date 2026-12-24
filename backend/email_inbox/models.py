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


class DraftBatch(models.Model):
    """One use of the email writer: a prompt, a sender address and the people to write to. Private to whoever made it."""

    class Kind(models.TextChoices):
        LETTER = 'LETTER', 'Letter'
        DOCUMENT = 'DOCUMENT', 'Document'

    prompt = models.TextField(max_length=4000)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.LETTER)
    # Prospecting mail carries an unsubscribe link and never goes to someone who opted out.
    is_prospecting = models.BooleanField(default=False)
    address = models.ForeignKey(EmailAddress, related_name='draft_batches', on_delete=models.CASCADE)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='draft_batches', on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.prompt[:60]


class EmailDraft(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'To write'
        READY = 'READY', 'Ready'
        REVIEW = 'REVIEW', 'To review'
        SKIPPED = 'SKIPPED', 'Skipped'
        SENDING = 'SENDING', 'Sending'
        SENT = 'SENT', 'Sent'

    batch = models.ForeignKey(DraftBatch, related_name='drafts', on_delete=models.CASCADE)
    to_address = models.EmailField()
    data = models.JSONField(default=dict, blank=True)  # what the AI may use; never contains to_address
    contact = models.ForeignKey('crmapp.Contact', related_name='email_drafts', on_delete=models.SET_NULL, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    subject = models.CharField(max_length=255, blank=True, default='')
    body = models.TextField(blank=True, default='')
    facts = models.JSONField(default=list, blank=True)
    # Why a person should look: codes (INVENTS, OFF_PROMPT, NOT_CONCERNED, UNCHECKED) and what the writer found missing.
    flags = models.JSONField(default=list, blank=True)
    missing = models.JSONField(default=list, blank=True)
    edited = models.BooleanField(default=False)
    thread = models.ForeignKey(EmailThread, related_name='drafts', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['batch', 'to_address'], name='one_draft_per_person_per_batch')]


class EmailOptOut(models.Model):
    """Someone who used the unsubscribe link: prospecting emails skip them for good."""

    address = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.address
