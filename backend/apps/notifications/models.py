import uuid

from django.conf import settings
from django.db import models


class Notification(models.Model):
    class EventType(models.TextChoices):
        TICKET_ASSIGNED = 'TICKET_ASSIGNED', 'Заявка назначена'
        TICKET_NEEDS_ASSIGNMENT = (
            'TICKET_NEEDS_ASSIGNMENT',
            'Нужно назначить исполнителя',
        )
        TICKET_STATUS_CHANGED = 'TICKET_STATUS_CHANGED', 'Статус заявки изменён'
        TICKET_RETURNED = 'TICKET_RETURNED', 'Заявка возвращена в работу'
        PUBLIC_COMMENT = 'PUBLIC_COMMENT', 'Публичный комментарий'
        INTERNAL_COMMENT = 'INTERNAL_COMMENT', 'Сообщение внутреннего чата'

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='получатель',
    )
    ticket = models.ForeignKey(
        'tickets.Ticket',
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name='заявка',
    )
    event_type = models.CharField(
        'событие',
        max_length=32,
        choices=EventType.choices,
    )
    title = models.CharField('заголовок', max_length=200)
    body = models.TextField('текст')
    is_read = models.BooleanField('прочитано', default=False)
    created_at = models.DateTimeField('создано', auto_now_add=True)

    class Meta:
        verbose_name = 'уведомление'
        verbose_name_plural = 'уведомления'
        ordering = ('-created_at',)

    def __str__(self) -> str:
        return self.title
