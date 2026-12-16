from django.db import models


class ConfigVersion(models.Model):
    """One row (pk=1). Every configuration write raises `version` in the same transaction, through
    `config.registry.bump()`; workers compare it with their cached copy to know when to reload (spec 003 §7.1)."""

    version = models.PositiveBigIntegerField(default=1)

    def __str__(self):
        return f'config v{self.version}'
