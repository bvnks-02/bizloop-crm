from django.db import migrations, models


def create_row(apps, schema_editor):
    apps.get_model('config', 'ConfigVersion').objects.get_or_create(pk=1, defaults={'version': 1})


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name='ConfigVersion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('version', models.PositiveBigIntegerField(default=1)),
            ],
        ),
        migrations.RunPython(create_row, migrations.RunPython.noop),
    ]
