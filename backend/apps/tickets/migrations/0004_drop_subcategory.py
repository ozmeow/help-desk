import django.db.models.deletion
from django.db import migrations, models


def copy_category_from_subcategory(apps, schema_editor):
    Ticket = apps.get_model('tickets', 'Ticket')
    for ticket in Ticket.objects.exclude(subcategory_id=None).select_related('subcategory'):
        ticket.category_id = ticket.subcategory.category_id
        ticket.save(update_fields=['category_id'])


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0003_categories'),
    ]

    operations = [
        migrations.AddField(
            model_name='ticket',
            name='category',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='tickets',
                to='tickets.category',
                verbose_name='категория',
            ),
        ),
        migrations.RunPython(copy_category_from_subcategory, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name='ticket',
            name='subcategory',
        ),
        migrations.DeleteModel(
            name='Subcategory',
        ),
    ]
