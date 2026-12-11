import uuid

from django.db import models


class Building(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    code = models.CharField('код', max_length=32, unique=True)
    name = models.CharField('название', max_length=100, unique=True)
    is_active = models.BooleanField('активен', default=True)

    class Meta:
        verbose_name = 'корпус'
        verbose_name_plural = 'корпуса'
        ordering = ('name',)

    def __str__(self) -> str:
        return self.name


class Floor(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    code = models.CharField('код', max_length=32)
    name = models.CharField('название', max_length=100)
    building = models.ForeignKey(
        Building,
        on_delete=models.CASCADE,
        related_name='floors',
        verbose_name='корпус',
    )
    is_active = models.BooleanField('активен', default=True)

    class Meta:
        verbose_name = 'этаж'
        verbose_name_plural = 'этажи'
        ordering = ('building', 'name')
        constraints = [
            models.UniqueConstraint(
                fields=('building', 'name'),
                name='unique_floor_per_building',
            ),
            models.UniqueConstraint(
                fields=('building', 'code'),
                name='unique_floor_code_per_building',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.building} / {self.name}'


class Room(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    code = models.CharField('код', max_length=32)
    name = models.CharField('название', max_length=100)
    floor = models.ForeignKey(
        Floor,
        on_delete=models.CASCADE,
        related_name='rooms',
        verbose_name='этаж',
    )
    is_active = models.BooleanField('активен', default=True)

    class Meta:
        verbose_name = 'помещение'
        verbose_name_plural = 'помещения'
        ordering = ('floor', 'name')
        constraints = [
            models.UniqueConstraint(
                fields=('floor', 'name'),
                name='unique_room_per_floor',
            ),
            models.UniqueConstraint(
                fields=('floor', 'code'),
                name='unique_room_code_per_floor',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.floor} / {self.name}'
