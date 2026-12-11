import uuid

from django.db import models


class TicketType(models.Model):
    id = models.PositiveSmallIntegerField('код API', primary_key=True)
    code = models.CharField('код', max_length=16, unique=True)
    name = models.CharField('название', max_length=100)
    is_active = models.BooleanField('активен', default=True)

    class Meta:
        verbose_name = 'тип заявки'
        verbose_name_plural = 'типы заявок'
        ordering = ('id',)

    def __str__(self) -> str:
        return self.name


class Category(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    code = models.CharField('код', max_length=32, unique=True)
    name = models.CharField('название', max_length=200)
    is_active = models.BooleanField('активна', default=True)

    class Meta:
        db_table = 'tickets_category'
        verbose_name = 'категория'
        verbose_name_plural = 'категории'
        ordering = ('name',)

    def __str__(self) -> str:
        return self.name
