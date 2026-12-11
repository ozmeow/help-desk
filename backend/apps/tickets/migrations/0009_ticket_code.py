from collections import defaultdict

from django.db import migrations, models
from django.utils import timezone


def fill_ticket_codes(apps, schema_editor):
    Ticket = apps.get_model('tickets', 'Ticket')
    TicketNumberSequence = apps.get_model('tickets', 'TicketNumberSequence')
    counters = defaultdict(int)
    for ticket in Ticket.objects.order_by('created_at', 'id'):
        year = timezone.localtime(ticket.created_at).year
        ticket.code = f'T{counters[year]:05d}-{year}'
        counters[year] += 1
        ticket.save(update_fields=['code'])
    for year, last_number in counters.items():
        TicketNumberSequence.objects.update_or_create(
            year=year,
            defaults={'last_number': last_number},
        )


def unfill_ticket_codes(apps, schema_editor):
    Ticket = apps.get_model('tickets', 'Ticket')
    TicketNumberSequence = apps.get_model('tickets', 'TicketNumberSequence')
    Ticket.objects.update(code=None)
    TicketNumberSequence.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0008_catalog_and_indexes'),
    ]

    operations = [
        migrations.CreateModel(
            name='TicketNumberSequence',
            fields=[
                (
                    'year',
                    models.PositiveIntegerField(
                        primary_key=True,
                        serialize=False,
                        verbose_name='год',
                    ),
                ),
                (
                    'last_number',
                    models.PositiveIntegerField(
                        default=0,
                        verbose_name='последний номер',
                    ),
                ),
            ],
            options={
                'verbose_name': 'нумерация заявок',
                'verbose_name_plural': 'нумерация заявок',
            },
        ),
        migrations.AddField(
            model_name='ticket',
            name='code',
            field=models.CharField(
                editable=False,
                max_length=16,
                null=True,
                unique=True,
                verbose_name='код',
            ),
        ),
        migrations.RunPython(fill_ticket_codes, unfill_ticket_codes),
        migrations.AlterField(
            model_name='ticket',
            name='code',
            field=models.CharField(
                editable=False,
                max_length=16,
                unique=True,
                verbose_name='код',
            ),
        ),
    ]
