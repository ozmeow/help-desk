from django.db import migrations


def seed_demo_campus(apps, schema_editor):
    Building = apps.get_model('locations', 'Building')
    Floor = apps.get_model('locations', 'Floor')
    Room = apps.get_model('locations', 'Room')

    def building(code, name):
        obj, _ = Building.objects.get_or_create(
            code=code,
            defaults={'name': name},
        )
        return obj

    def floor(building_obj, code, name):
        obj, _ = Floor.objects.get_or_create(
            building=building_obj,
            code=code,
            defaults={'name': name},
        )
        return obj

    def room(floor_obj, code, name):
        Room.objects.get_or_create(
            floor=floor_obj,
            code=code,
            defaults={'name': name},
        )

    campus_a = building('A', 'Корпус A')
    a1 = floor(campus_a, '1', '1')
    room(a1, '101', '101')
    room(a1, '102', '102 Лекторий')
    room(a1, '103', '103 Коворкинг')
    a2 = floor(campus_a, '2', '2')
    room(a2, '201', '201 Кластер')
    room(a2, '202', '202 Переговорная')

    campus_b = building('B', 'Корпус B')
    b1 = floor(campus_b, '1', '1')
    room(b1, '101', '101 Администрация')
    room(b1, '110', '110 Столовая')


class Migration(migrations.Migration):

    dependencies = [
        ('locations', '0002_codes_and_seed'),
    ]

    operations = [
        migrations.RunPython(seed_demo_campus, migrations.RunPython.noop),
    ]
