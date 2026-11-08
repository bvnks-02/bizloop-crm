from django.conf import settings
from django.db import models


class Notification(models.Model):
    """In-app notification and Telegram outbox in one table."""

    class Kind(models.TextChoices):
        ASSIGNED = 'ASSIGNED', 'Assignment'
        BLOCKED = 'BLOCKED', 'Blocker'
        DIGEST = 'DIGEST', 'Digest'
        REMINDER = 'REMINDER', 'Reminder'
        DEAL = 'DEAL', 'Deal update'
        FINANCE = 'FINANCE', 'Finance alert'
        SYSTEM = 'SYSTEM', 'System'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=200, blank=True)
    read = models.BooleanField(default=False, db_index=True)
    send_telegram = models.BooleanField(default=True)
    telegram_sent_at = models.DateTimeField(null=True, blank=True)
    telegram_error = models.CharField(max_length=255, blank=True)
    telegram_attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'read'])]

    def __str__(self):
        return self.title


class DigestRun(models.Model):
    """Guards against sending the same digest slot twice."""
    slot = models.CharField(max_length=20, unique=True)  # e.g. 2026-11-08T10:00
    created_at = models.DateTimeField(auto_now_add=True)


class BotState(models.Model):
    key = models.CharField(max_length=40, unique=True)
    value = models.CharField(max_length=200, blank=True)
