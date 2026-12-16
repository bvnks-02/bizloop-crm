import secrets

from django.conf import settings
from django.db import models


class Role(models.TextChoices):
    CEO = 'CEO', 'CEO'
    COO = 'COO', 'COO'
    HR = 'HR', 'HR'
    CTO = 'CTO', 'CTO'
    CMO = 'CMO', 'CMO'
    HEAD_AI = 'HEAD_AI', 'Head of AI Products'
    SALES = 'SALES', 'Sales'
    CONTRIBUTOR = 'CONTRIBUTOR', 'Contributor'


class Branch(models.TextChoices):
    ENGINEERING = 'ENGINEERING', 'Engineering & Software'
    MEDIA = 'MEDIA', 'Media & Marketing'
    AI = 'AI', 'AI Agents & SaaS'
    GENERAL = 'GENERAL', 'General'


# Branch led by each branch-head role.
HEAD_BRANCH = {
    Role.CTO: Branch.ENGINEERING,
    Role.CMO: Branch.MEDIA,
    Role.HEAD_AI: Branch.AI,
}


class Language(models.TextChoices):
    EN = 'en', 'English'
    FR = 'fr', 'Français'
    AR = 'ar', 'العربية'


def new_link_code():
    return secrets.token_urlsafe(9)


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CONTRIBUTOR, db_index=True)
    branch = models.CharField(max_length=20, choices=Branch.choices, default=Branch.GENERAL, db_index=True)
    job_title = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    skills = models.CharField(max_length=500, blank=True, help_text='Comma-separated skills')
    employee_id = models.CharField(max_length=30, blank=True)
    default_commission_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                                                  help_text='Percent, used as a default for commissions')
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.EN)
    dark_mode = models.BooleanField(default=False)
    notify_telegram = models.BooleanField(default=True)
    telegram_chat_id = models.CharField(max_length=40, blank=True)
    telegram_link_code = models.CharField(max_length=20, default=new_link_code, unique=True)
    # Set when someone else chose the password (new account, reset); the person must pick their own (B2-04).
    must_change_password = models.BooleanField(default=False)
    # Every token carries the version it was issued under; bumping it (password change, deactivation,
    # "sign out everywhere") refuses all earlier tokens, access tokens included (B1-04).
    session_version = models.PositiveIntegerField(default=0, editable=False)
    email_signature = models.TextField(blank=True, default='')

    def __str__(self):
        return f'{self.user.get_username()} ({self.role})'

    @property
    def head_branch(self):
        return HEAD_BRANCH.get(self.role)


class AuditLog(models.Model):
    class Action(models.TextChoices):
        CREATE = 'create', 'Create'
        UPDATE = 'update', 'Update'
        DELETE = 'delete', 'Delete'
        VOID = 'void', 'Void'
        LOGIN = 'login', 'Login'

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='audit_entries')
    action = models.CharField(max_length=10, choices=Action.choices)
    model = models.CharField(max_length=60, db_index=True)
    object_id = models.CharField(max_length=40, db_index=True)
    object_repr = models.CharField(max_length=200, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['model', 'object_id'])]

    def __str__(self):
        return f'{self.action} {self.model}#{self.object_id}'


class CompanySettings(models.Model):
    """The company's own identity and document defaults (audit F8-01, B4-07). One row, edited by the CEO.

    Nothing about the company lives in env or code: PDFs and new quotes/invoices read from here.
    Legal mentions depend on the tax regime (decision D4, to confirm with the accountant), so they are data.
    """
    class DocLanguage(models.TextChoices):
        FR = 'fr', 'Français'
        AR = 'ar', 'العربية'
        EN = 'en', 'English'

    PREFIX_HELP = 'Capital letters only, e.g. FAC. Changing it affects documents issued afterwards.'

    legal_name = models.CharField(max_length=200, default='Bizloop AI')
    trade_name = models.CharField(max_length=200, blank=True)
    legal_form = models.CharField(max_length=40, blank=True, help_text='SARL, EURL, SPA, personne physique…')
    capital = models.CharField(max_length=60, blank=True, help_text='Share capital as printed, e.g. 100 000,00 DA')
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    website = models.CharField(max_length=120, blank=True)
    nif = models.CharField('NIF', max_length=30, blank=True)
    nis = models.CharField('NIS', max_length=30, blank=True)
    rc = models.CharField('RC', max_length=40, blank=True)
    ai = models.CharField('Article d\'imposition', max_length=30, blank=True)
    bank_name = models.CharField(max_length=120, blank=True)
    rib = models.CharField('RIB', max_length=40, blank=True)
    ccp = models.CharField('CCP', max_length=40, blank=True)
    logo = models.ImageField(upload_to='company/', null=True, blank=True)
    default_tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    tax_exemption_text = models.CharField(max_length=255, blank=True,
                                          help_text='Printed when an invoice has no tax, e.g. the exemption article')
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    quote_validity_days = models.PositiveSmallIntegerField(default=30)
    legal_footer = models.TextField(blank=True)
    document_language = models.CharField(max_length=2, choices=DocLanguage.choices, default=DocLanguage.FR)
    invoice_prefix = models.CharField(max_length=6, default='INV', help_text=PREFIX_HELP)
    quote_prefix = models.CharField(max_length=6, default='Q', help_text=PREFIX_HELP)
    credit_note_prefix = models.CharField(max_length=6, default='AV', help_text=PREFIX_HELP)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'company settings'
        verbose_name_plural = 'company settings'

    def __str__(self):
        return self.legal_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class PersonalAccessToken(models.Model):
    """A long-lived token that acts as its user, for the MCP server and scripts (spec 003 §6).

    Only the SHA-256 of the token is stored; the clear token is shown once, when it is issued. A `read` token is
    refused on every write. Ending a user's sessions (password change, "sign out everywhere") revokes their tokens.
    """

    PREFIX = 'bzl_'

    class Scope(models.TextChoices):
        READ = 'read', 'Read only'
        WRITE = 'write', 'Read and write'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name='access_tokens', on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    prefix = models.CharField(max_length=12, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    scope = models.CharField(max_length=5, choices=Scope.choices, default=Scope.WRITE)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.prefix}…)'

    @staticmethod
    def hash(token):
        import hashlib
        return hashlib.sha256(token.encode()).hexdigest()

    @classmethod
    def issue(cls, user, name, scope='write', days=90):
        from datetime import timedelta

        from django.utils import timezone
        token = cls.PREFIX + secrets.token_urlsafe(32)
        row = cls.objects.create(user=user, name=name, scope=scope, prefix=token[:12], token_hash=cls.hash(token),
                                 expires_at=timezone.now() + timedelta(days=days) if days else None)
        return row, token
