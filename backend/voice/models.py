from django.conf import settings
from django.db import models


class VoiceLog(models.Model):
    """Every voice request: transcript, extracted draft, and what the user finally saved."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='voice_logs')
    transcript = models.TextField()
    intent = models.CharField(max_length=20, blank=True)
    draft = models.JSONField(default=dict, blank=True)
    engine = models.CharField(max_length=20, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    confirmed_model = models.CharField(max_length=60, blank=True)
    confirmed_object_id = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
