from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('notifications', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='notification',
            name='event_type',
            field=models.CharField(
                choices=[
                    ('TICKET_ASSIGNED', 'Заявка назначена'),
                    ('TICKET_NEEDS_ASSIGNMENT', 'Нужно назначить исполнителя'),
                    ('TICKET_STATUS_CHANGED', 'Статус заявки изменён'),
                    ('TICKET_RETURNED', 'Заявка возвращена в работу'),
                ],
                max_length=32,
                verbose_name='событие',
            ),
        ),
    ]
