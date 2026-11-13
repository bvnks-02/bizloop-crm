"""Every existing commission transaction becomes a CommissionPayout linked to it (audit 1.7)."""
from django.db import migrations


def forwards(apps, schema_editor):
    Transaction = apps.get_model('finance', 'Transaction')
    CommissionPayout = apps.get_model('finance', 'CommissionPayout')
    for tx in Transaction.objects.filter(commission__isnull=False, commission_payout__isnull=True).order_by('id'):
        payout = CommissionPayout.objects.create(
            commission_id=tx.commission_id, amount=tx.amount, date=tx.date, money_account_id=tx.money_account_id,
            paid_by_id=tx.created_by_id, voided=tx.voided, void_reason=tx.void_reason)
        Transaction.objects.filter(pk=tx.pk).update(commission_payout=payout)


def backwards(apps, schema_editor):
    Transaction = apps.get_model('finance', 'Transaction')
    Transaction.objects.update(commission_payout=None)
    apps.get_model('finance', 'CommissionPayout').objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [('finance', '0006_commission_payouts')]
    operations = [migrations.RunPython(forwards, backwards)]
