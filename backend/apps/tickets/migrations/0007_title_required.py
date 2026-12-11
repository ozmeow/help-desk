from django.db import migrations, models


def fill_empty_titles(apps, schema_editor):
    Ticket = apps.get_model('tickets', 'Ticket')
    for ticket in Ticket.objects.filter(title=''):
        snippet = (ticket.description or '').strip().replace('\n', ' ')[:200]
        ticket.title = snippet or 'Заявка'
        ticket.save(update_fields=['title'])


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0006_remove_notification'),
    ]

    operations = [
        migrations.RunPython(fill_empty_titles, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='ticket',
            name='title',
            field=models.CharField(max_length=200, verbose_name='название'),
        ),
        migrations.AlterField(
            model_name='ticket',
            name='description',
            field=models.TextField(blank=True, verbose_name='описание'),
        ),
    ]
