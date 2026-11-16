"""Remove password hashes and Telegram codes copied into the audit log before 0.6 (audit B2-02)."""
from django.db import migrations

SECRETS = ('password', 'telegram_link_code', 'telegram_chat_id', 'last_login')


def purge(apps, schema_editor):
    AuditLog = apps.get_model('core', 'AuditLog')
    rows = AuditLog.objects.filter(model__in=['auth.user', 'core.profile'])
    for row in rows.iterator():
        changes = dict(row.changes or {})
        touched = False
        for key in SECRETS:
            if key in changes:
                value = changes.pop(key)
                touched = True
                if key == 'password' and value:
                    changes['password'] = 'changed'
        if touched:
            row.changes = changes
            row.save(update_fields=['changes'])


class Migration(migrations.Migration):
    dependencies = [('core', '0001_initial')]
    operations = [migrations.RunPython(purge, migrations.RunPython.noop)]
