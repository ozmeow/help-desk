from django.db import migrations, models


def fill_location_codes(apps, schema_editor):
    Building = apps.get_model('locations', 'Building')
    Floor = apps.get_model('locations', 'Floor')
    Room = apps.get_model('locations', 'Room')
    for building in Building.objects.all():
        building.code = str(building.id).replace('-', '')
        building.save(update_fields=['code'])
    for floor in Floor.objects.all():
        floor.code = str(floor.id).replace('-', '')
        floor.save(update_fields=['code'])
    for room in Room.objects.all():
        room.code = str(room.id).replace('-', '')
        room.save(update_fields=['code'])


def seed_demo_location(apps, schema_editor):
    Building = apps.get_model('locations', 'Building')
    Floor = apps.get_model('locations', 'Floor')
    Room = apps.get_model('locations', 'Room')
    if Building.objects.exists():
        return
    building = Building.objects.create(code='A', name='Корпус A')
    floor = Floor.objects.create(code='1', name='1', building=building)
    Room.objects.create(code='101', name='101', floor=floor)


class Migration(migrations.Migration):

    dependencies = [
        ('locations', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='building',
            name='code',
            field=models.CharField(max_length=32, null=True, verbose_name='код'),
        ),
        migrations.AddField(
            model_name='floor',
            name='code',
            field=models.CharField(max_length=32, null=True, verbose_name='код'),
        ),
        migrations.AddField(
            model_name='room',
            name='code',
            field=models.CharField(max_length=32, null=True, verbose_name='код'),
        ),
        migrations.RunPython(fill_location_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='building',
            name='code',
            field=models.CharField(max_length=32, unique=True, verbose_name='код'),
        ),
        migrations.AlterField(
            model_name='floor',
            name='code',
            field=models.CharField(max_length=32, verbose_name='код'),
        ),
        migrations.AlterField(
            model_name='room',
            name='code',
            field=models.CharField(max_length=32, verbose_name='код'),
        ),
        migrations.AddConstraint(
            model_name='floor',
            constraint=models.UniqueConstraint(
                fields=('building', 'code'),
                name='unique_floor_code_per_building',
            ),
        ),
        migrations.AddConstraint(
            model_name='room',
            constraint=models.UniqueConstraint(
                fields=('floor', 'code'),
                name='unique_room_code_per_floor',
            ),
        ),
        migrations.RunPython(seed_demo_location, migrations.RunPython.noop),
    ]
