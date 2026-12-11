import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('tickets', '0006_remove_notification'),
    ]

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                (
                    'id',
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    'event_type',
                    models.CharField(
                        choices=[('TICKET_ASSIGNED', 'Заявка назначена')],
                        max_length=32,
                        verbose_name='событие',
                    ),
                ),
                ('title', models.CharField(max_length=200, verbose_name='заголовок')),
                ('body', models.TextField(verbose_name='текст')),
                (
                    'is_read',
                    models.BooleanField(default=False, verbose_name='прочитано'),
                ),
                (
                    'created_at',
                    models.DateTimeField(auto_now_add=True, verbose_name='создано'),
                ),
                (
                    'recipient',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='notifications',
                        to=settings.AUTH_USER_MODEL,
                        verbose_name='получатель',
                    ),
                ),
                (
                    'ticket',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='notifications',
                        to='tickets.ticket',
                        verbose_name='заявка',
                    ),
                ),
            ],
            options={
                'verbose_name': 'уведомление',
                'verbose_name_plural': 'уведомления',
                'ordering': ('-created_at',),
            },
        ),
    ]
