import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        REQUESTER = 'REQ', 'Заявитель'
        ASSIGNEE = 'ASG', 'Исполнитель'
        DISPATCHER = 'DSP', 'Диспетчер'
        AHO_HEAD = 'AHO', 'Руководитель АХО'
        ADMIN = 'ADM', 'Администратор'

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    first_name = models.CharField('имя', max_length=100)
    last_name = models.CharField('фамилия', max_length=100)
    middle_name = models.CharField('отчество', max_length=100, blank=True)
    email = models.EmailField('email', unique=True)
    phone = models.CharField('телефон', max_length=32, blank=True)
    requester_kind = models.CharField(
        'тип заявителя',
        max_length=32,
        default='peer',
    )
    role = models.CharField(
        'роль',
        max_length=3,
        choices=Role.choices,
        default=Role.REQUESTER,
    )

    class Meta:
        verbose_name = 'пользователь'
        verbose_name_plural = 'пользователи'
        ordering = ('last_name', 'first_name')

    def __str__(self) -> str:
        return self.get_full_name() or self.username
