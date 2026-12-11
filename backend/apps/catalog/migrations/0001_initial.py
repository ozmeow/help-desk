import uuid

from django.db import migrations, models


def seed_ticket_types(apps, schema_editor):
    TicketType = apps.get_model('catalog', 'TicketType')
    TicketType.objects.get_or_create(
        id=1,
        defaults={'code': 'EMERGENCY', 'name': 'Аварийная', 'is_active': True},
    )
    TicketType.objects.get_or_create(
        id=2,
        defaults={'code': 'SERVICE', 'name': 'Обслуживание', 'is_active': True},
    )


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('tickets', '0007_title_required'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name='Category',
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
                            'code',
                            models.CharField(
                                max_length=32,
                                unique=True,
                                verbose_name='код',
                            ),
                        ),
                        (
                            'name',
                            models.CharField(
                                max_length=200,
                                verbose_name='название',
                            ),
                        ),
                        (
                            'is_active',
                            models.BooleanField(
                                default=True,
                                verbose_name='активна',
                            ),
                        ),
                    ],
                    options={
                        'verbose_name': 'категория',
                        'verbose_name_plural': 'категории',
                        'ordering': ('name',),
                        'db_table': 'tickets_category',
                    },
                ),
            ],
            database_operations=[],
        ),
        migrations.CreateModel(
            name='TicketType',
            fields=[
                (
                    'id',
                    models.PositiveSmallIntegerField(
                        primary_key=True,
                        serialize=False,
                        verbose_name='код API',
                    ),
                ),
                (
                    'code',
                    models.CharField(max_length=16, unique=True, verbose_name='код'),
                ),
                (
                    'name',
                    models.CharField(max_length=100, verbose_name='название'),
                ),
                (
                    'is_active',
                    models.BooleanField(default=True, verbose_name='активен'),
                ),
            ],
            options={
                'verbose_name': 'тип заявки',
                'verbose_name_plural': 'типы заявок',
                'ordering': ('id',),
            },
        ),
        migrations.RunPython(seed_ticket_types, migrations.RunPython.noop),
    ]
