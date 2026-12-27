from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('tenis_app', '0011_normalize_supertiebreaks')]

    operations = [
        migrations.AlterField(
            model_name='zapas', name='set1',
            field=models.CharField(choices=[('0:0', '---'), ('6:0', '6:0'), ('6:S', '6:S'), ('6:1', '6:1'), ('6:2', '6:2'), ('6:3', '6:3'), ('6:4', '6:4'), ('7:5', '7:5'), ('7:6', '7:6'), ('0:6', '0:6'), ('S:6', 'S:6'), ('1:6', '1:6'), ('2:6', '2:6'), ('3:6', '3:6'), ('4:6', '4:6'), ('5:7', '5:7'), ('6:7', '6:7')], default='0:0', max_length=5),
        ),
        migrations.AlterField(
            model_name='zapas', name='set2',
            field=models.CharField(choices=[('0:0', '---'), ('6:0', '6:0'), ('6:S', '6:S'), ('6:1', '6:1'), ('6:2', '6:2'), ('6:3', '6:3'), ('6:4', '6:4'), ('7:5', '7:5'), ('7:6', '7:6'), ('0:6', '0:6'), ('S:6', 'S:6'), ('1:6', '1:6'), ('2:6', '2:6'), ('3:6', '3:6'), ('4:6', '4:6'), ('5:7', '5:7'), ('6:7', '6:7')], default='0:0', max_length=5),
        ),
    ]
