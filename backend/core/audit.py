from decimal import Decimal

from django.db import models, transaction
from django.db.models import ProtectedError
from rest_framework.exceptions import ValidationError

from .models import AuditLog


def _value(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, Decimal):
        return str(v)
    if hasattr(v, 'isoformat'):
        return v.isoformat()
    if hasattr(v, 'name'):  # files
        return v.name or None
    return str(v)


# Never copied into the audit log (audit B2-02). Password changes are logged as `password: changed`.
SECRET_FIELDS = {'password', 'telegram_link_code', 'telegram_chat_id', 'last_login', 'token_hash'}


def snapshot(instance):
    data = {}
    for field in instance._meta.concrete_fields:
        if field.name in SECRET_FIELDS:
            continue
        if isinstance(field, models.ForeignKey):
            data[field.name] = getattr(instance, field.attname)
        else:
            data[field.name] = _value(getattr(instance, field.attname))
    return data


def diff(before, after):
    return {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}


def record(actor, action, instance, changes=None):
    AuditLog.objects.create(
        actor=actor if actor and actor.is_authenticated else None,
        action=action,
        model=instance._meta.label_lower,
        object_id=str(instance.pk),
        object_repr=str(instance)[:200],
        changes=changes or {},
    )


def audited_update(actor, instance, **fields):
    """Change fields on one record and write the audit row (use instead of bulk `update()`, audit B2-12)."""
    before = snapshot(instance)
    for k, v in fields.items():
        setattr(instance, k, v)
    changes = diff(before, snapshot(instance))
    if not changes:
        return instance
    update_fields = list(fields)
    if any(f.name == 'updated_at' for f in instance._meta.concrete_fields):
        update_fields.append('updated_at')
    instance.save(update_fields=update_fields)
    record(actor, AuditLog.Action.UPDATE, instance, changes)
    return instance


class AuditMixin:
    """ViewSet mixin that records create/update/delete in the audit log (constitution IV)."""

    def audit_snapshot(self, instance):
        """What gets compared before/after a write. Override to include related rows (e.g. a user's profile)."""
        return snapshot(instance)

    def audit_extra(self, serializer):
        """Changes that a snapshot cannot see, such as `password: changed`."""
        return {}

    @transaction.atomic
    def perform_create(self, serializer):
        extra = self.audit_extra(serializer)
        instance = serializer.save(**self.get_create_kwargs())
        record(self.request.user, AuditLog.Action.CREATE, instance, {**self.audit_snapshot(instance), **extra})
        self.after_save(instance, created=True, before=None)

    @transaction.atomic
    def perform_update(self, serializer):
        before = self.audit_snapshot(serializer.instance)
        extra = self.audit_extra(serializer)
        instance = serializer.save()
        changes = {**diff(before, self.audit_snapshot(instance)), **extra}
        if changes:
            record(self.request.user, AuditLog.Action.UPDATE, instance, changes)
        self.after_save(instance, created=False, before=before)

    def perform_destroy(self, instance):
        data, pk, label, repr_ = snapshot(instance), instance.pk, instance._meta.label_lower, str(instance)[:200]
        try:
            with transaction.atomic():
                instance.delete()
                AuditLog.objects.create(actor=self.request.user if self.request.user.is_authenticated else None,
                                        action=AuditLog.Action.DELETE, model=label, object_id=str(pk),
                                        object_repr=repr_, changes=data)
        except ProtectedError as e:
            kinds = sorted({str(o._meta.verbose_name_plural) for o in e.protected_objects})
            raise ValidationError({'detail': f'Cannot delete: linked {", ".join(kinds)} exist. '
                                             'Deactivate or archive it instead.'})

    def get_create_kwargs(self):
        return {}

    def after_save(self, instance, created, before):
        pass
