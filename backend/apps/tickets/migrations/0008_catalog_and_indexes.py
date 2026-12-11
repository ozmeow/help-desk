import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0001_initial'),
        ('tickets', '0007_title_required'),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name='ticket',
                    name='category',
                    field=models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name='tickets',
                        to='catalog.category',
                        verbose_name='категория',
                    ),
                ),
                migrations.DeleteModel(name='Category'),
            ],
            database_operations=[],
        ),
        migrations.AddIndex(
            model_name='ticket',
            index=models.Index(
                fields=['status'],
                name='ticket_status_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='ticket',
            index=models.Index(
                fields=['requester', 'removed_at'],
                name='ticket_requester_idx',
            ),
        ),
        migrations.AddIndex(
            model_name='ticket',
            index=models.Index(
                fields=['assignee', 'removed_at'],
                name='ticket_assignee_idx',
            ),
        ),
    ]
