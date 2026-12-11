import django.db.models.deletion
import uuid
from django.db import migrations, models


def seed_catalog(apps, schema_editor):
    Category = apps.get_model('tickets', 'Category')
    Subcategory = apps.get_model('tickets', 'Subcategory')
    from apps.tickets.catalog import CATEGORIES

    for item in CATEGORIES:
        code, name, *rest = item
        category, _ = Category.objects.get_or_create(
            code=code,
            defaults={'name': name, 'is_active': True},
        )
        if not rest:
            continue
        for sub_code, sub_name in rest[0]:
            Subcategory.objects.get_or_create(
                category=category,
                code=sub_code,
                defaults={'name': sub_name, 'is_active': True},
            )


class Migration(migrations.Migration):

    dependencies = [
        ('tickets', '0002_ticket_kind_and_priority'),
    ]

    operations = [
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
                ('code', models.CharField(max_length=32, unique=True, verbose_name='код')),
                ('name', models.CharField(max_length=200, verbose_name='название')),
                ('is_active', models.BooleanField(default=True, verbose_name='активна')),
            ],
            options={
                'verbose_name': 'категория',
                'verbose_name_plural': 'категории',
                'ordering': ('name',),
            },
        ),
        migrations.CreateModel(
            name='Subcategory',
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
                ('code', models.CharField(max_length=32, verbose_name='код')),
                ('name', models.CharField(max_length=200, verbose_name='название')),
                ('is_active', models.BooleanField(default=True, verbose_name='активна')),
                (
                    'category',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='subcategories',
                        to='tickets.category',
                        verbose_name='категория',
                    ),
                ),
            ],
            options={
                'verbose_name': 'подкатегория',
                'verbose_name_plural': 'подкатегории',
                'ordering': ('category', 'name'),
            },
        ),
        migrations.AddConstraint(
            model_name='subcategory',
            constraint=models.UniqueConstraint(
                fields=('category', 'code'),
                name='unique_subcategory_code_per_category',
            ),
        ),
        migrations.AddField(
            model_name='ticket',
            name='subcategory',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='tickets',
                to='tickets.subcategory',
                verbose_name='подкатегория',
            ),
        ),
        migrations.RunPython(seed_catalog, migrations.RunPython.noop),
    ]
