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
