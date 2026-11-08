from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('crmapp', '0004_alter_account_id_alter_activity_id_and_more')]

    operations = [
        migrations.RenameField(model_name='account', old_name='Name', new_name='name'),
    ]
