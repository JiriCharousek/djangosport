from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('tenis_app', '0012_set_retirement_choices')]

    operations = [
        migrations.AddField(
            model_name='zapas', name='cas_odehrani',
            field=models.TimeField(blank=True, null=True, verbose_name='Čas odehrání'),
        ),
    ]
