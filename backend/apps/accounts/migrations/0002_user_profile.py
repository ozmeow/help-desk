from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='middle_name',
            field=models.CharField(blank=True, max_length=100, verbose_name='отчество'),
        ),
        migrations.AddField(
            model_name='user',
            name='requester_kind',
            field=models.CharField(
                default='peer',
                max_length=32,
                verbose_name='тип заявителя',
            ),
        ),
    ]
