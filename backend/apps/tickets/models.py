import uuid

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.roles import can_assign_tickets

from .exceptions import TicketConflict


class TicketNumberSequence(models.Model):
    year = models.PositiveIntegerField('год', primary_key=True)
    last_number = models.PositiveIntegerField('последний номер', default=0)

    class Meta:
        verbose_name = 'нумерация заявок'
        verbose_name_plural = 'нумерация заявок'

    def __str__(self) -> str:
        return f'{self.year}: {self.last_number}'


def allocate_ticket_code(year: int | None = None) -> str:
    year = year if year is not None else timezone.localtime().year
    with transaction.atomic():
        sequence, _ = TicketNumberSequence.objects.select_for_update().get_or_create(
            year=year,
            defaults={'last_number': 0},
        )
        code = f'T{sequence.last_number:05d}-{year}'
        sequence.last_number += 1
        sequence.save(update_fields=['last_number'])
    return code


class Ticket(models.Model):
    class Status(models.TextChoices):
        NEW = 'NEW', 'Новая'
        ASSIGNED = 'ASN', 'Назначена'
        IN_PROGRESS = 'WRK', 'В работе'
        DONE = 'DON', 'Выполнена'
        CLOSED = 'CLS', 'Закрыта'
        POSTPONED = 'POS', 'Отложена'

    STATUS_TO_API = {
        Status.NEW: 'NEW',
        Status.ASSIGNED: 'ASSIGNED',
        Status.IN_PROGRESS: 'IN_PROGRESS',
        Status.DONE: 'DONE',
        Status.CLOSED: 'CLOSED',
        Status.POSTPONED: 'POSTPONED',
    }
    STATUS_FROM_QUERY = {
        **{name: code for code, name in STATUS_TO_API.items()},
        **{code: code for code in STATUS_TO_API},
    }

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Низкий'
        NORMAL = 'NRM', 'Обычный'
        HIGH = 'HGH', 'Высокий'

    PRIORITY_TO_API = {
        Priority.LOW: 'LOW',
        Priority.NORMAL: 'NORMAL',
        Priority.HIGH: 'HIGH',
    }
    PRIORITY_FROM_API = {
        **{name: code for code, name in PRIORITY_TO_API.items()},
        **{code: code for code in PRIORITY_TO_API},
    }

    class TicketKind(models.TextChoices):
        SERVICE = 'SERVICE', 'Сервисная'
        EMERGENCY = 'EMERGENCY', 'Аварийная'

    TYPE_ID_BY_KIND = {
        TicketKind.EMERGENCY: 1,
        TicketKind.SERVICE: 2,
    }
    KIND_BY_TYPE_ID = {
        type_id: kind for kind, type_id in TYPE_ID_BY_KIND.items()
    }

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    code = models.CharField(
        'код',
        max_length=16,
        unique=True,
        editable=False,
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='created_tickets',
        verbose_name='заявитель',
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_tickets',
        null=True,
        blank=True,
        verbose_name='исполнитель',
    )
    room = models.ForeignKey(
        'locations.Room',
        on_delete=models.PROTECT,
        related_name='tickets',
        verbose_name='помещение',
    )
    category = models.ForeignKey(
        'catalog.Category',
        on_delete=models.PROTECT,
        related_name='tickets',
        verbose_name='категория',
        null=True,
        blank=True,
    )
    title = models.CharField('название', max_length=200)
    ticket_kind = models.CharField(
        'тип заявки',
        max_length=16,
        choices=TicketKind.choices,
        default=TicketKind.SERVICE,
    )
    description = models.TextField('описание', blank=True)
    status = models.CharField(
        'статус',
        max_length=3,
        choices=Status.choices,
        default=Status.NEW,
    )
    priority = models.CharField(
        'приоритет',
        max_length=3,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )
    created_at = models.DateTimeField('создана', auto_now_add=True)
    updated_at = models.DateTimeField('обновлена', auto_now=True)
    closed_at = models.DateTimeField('закрыта', null=True, blank=True)
    removed_at = models.DateTimeField(
        'логически удалена',
        null=True,
        blank=True,
    )

    class Meta:
        verbose_name = 'заявка'
        verbose_name_plural = 'заявки'
        ordering = ('-created_at',)
        indexes = [
            models.Index(fields=['status'], name='ticket_status_idx'),
            models.Index(
                fields=['requester', 'removed_at'],
                name='ticket_requester_idx',
            ),
            models.Index(
                fields=['assignee', 'removed_at'],
                name='ticket_assignee_idx',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.code} {self.title}'

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = allocate_ticket_code()
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                kwargs['update_fields'] = {*update_fields, 'code'}
        super().save(*args, **kwargs)

    def lock_for_workflow(self):
        self.refresh_from_db(from_queryset=Ticket.objects.select_for_update())
        self.__dict__.pop('_public_comments', None)
        if self.removed_at:
            raise TicketConflict('TICKET_REMOVED', 'Заявка уже удалена.')

    def validate_assignment(self, assignee, actor):
        if not can_assign_tickets(actor):
            raise PermissionDenied(
                'Назначать исполнителя может диспетчер или администратор.',
            )
        if self.status not in (self.Status.NEW, self.Status.ASSIGNED):
            raise TicketConflict(
                'TICKET_NOT_ASSIGNABLE',
                'Назначить исполнителя можно только для новой или уже назначенной заявки.',
            )
        if not assignee.is_active or assignee.role != User.Role.ASSIGNEE:
            raise ValidationError({'assignee': 'Выберите действующего исполнителя.'})

    def validate_priority_change(self, actor):
        from .workflow import PRIORITY_OPEN_STATUSES

        if not can_assign_tickets(actor):
            raise PermissionDenied('Менять приоритет может диспетчер или администратор.')
        if self.removed_at or self.status not in PRIORITY_OPEN_STATUSES:
            raise TicketConflict('TICKET_PRIORITY_LOCKED', 'Приоритет можно изменить только до передачи на приёмку.')

    @transaction.atomic
    def change_priority(self, priority, actor):
        self.lock_for_workflow()
        self.validate_priority_change(actor)
        if self.priority != priority:
            previous = self.get_priority_display()
            self.priority = priority
            self.save(update_fields=['priority', 'updated_at'])
            TicketComment.objects.create(
                ticket=self, author=actor, comment_type=TicketComment.CommentType.INTERNAL,
                body=f'Приоритет изменён с «{previous}» на «{self.get_priority_display()}».',
            )
        return self

    def add_public_comment(self, body, actor):
        return self.add_comment(body, actor, internal=False)

    @transaction.atomic
    def add_comment(self, body, actor, *, internal):
        from apps.notifications.notify import notify_internal_comment, notify_public_comment
        from .workflow import can_comment, can_use_internal_chat

        self.lock_for_workflow()
        allowed = can_use_internal_chat if internal else can_comment
        if not allowed(actor, self):
            raise PermissionDenied('Вы не можете комментировать эту заявку.')
        comment = TicketComment.objects.create(
            ticket=self, author=actor, body=body,
            comment_type=TicketComment.CommentType.STAFF_CHAT if internal else TicketComment.CommentType.PUBLIC,
        )
        if internal:
            transaction.on_commit(lambda: notify_internal_comment(comment.pk))
        elif actor.pk != self.requester_id:
            transaction.on_commit(lambda: notify_public_comment(comment.pk))
        return comment

    @transaction.atomic
    def assign_to(self, assignee, actor):
        self.lock_for_workflow()
        self.validate_assignment(assignee, actor)
        self.assignee = assignee
        self.status = self.Status.ASSIGNED
        self.save(update_fields=['assignee', 'status', 'updated_at'])
        return self

    def validate_status_change(self, new_status, actor, comment):
        from .workflow import TRANSITIONS, can_apply_status

        if new_status == self.status:
            raise TicketConflict(
                'TICKET_STATUS_UNCHANGED',
                'Заявка уже в этом статусе.',
            )
        if (
            self.status == self.Status.DONE
            and new_status == self.Status.IN_PROGRESS
        ):
            raise TicketConflict(
                'REOPEN_REQUIRED',
                'Для возврата в работу укажите комментарий через переоткрытие.',
            )
        if (
            new_status == self.Status.POSTPONED
            and self.ticket_kind == self.TicketKind.EMERGENCY
        ):
            raise TicketConflict(
                'EMERGENCY_NOT_POSTPONABLE',
                'Аварийную заявку нельзя отложить.',
            )
        if not can_apply_status(actor, self, new_status):
            if (self.status, new_status) not in TRANSITIONS:
                raise TicketConflict(
                    'TICKET_STATUS_CONFLICT',
                    'Этот переход статуса не предусмотрен.',
                )
            raise PermissionDenied('Недостаточно прав для смены статуса.')
        if new_status == self.Status.DONE and not comment.strip():
            raise ValidationError({'comment': 'При выполнении заявки укажите комментарий.'})

    @transaction.atomic
    def apply_status(self, new_status: str, actor, comment: str = ''):
        self.lock_for_workflow()
        comment = comment.strip()
        self.validate_status_change(new_status, actor, comment)
        if new_status == self.Status.DONE:
            TicketComment.objects.create(
                ticket=self,
                author=actor,
                comment_type=TicketComment.CommentType.PUBLIC,
                body=comment,
            )
            self._status_comment = comment
            self._comment_author_role = actor.role
        self.status = new_status
        update_fields = ['status', 'updated_at']
        if new_status == self.Status.CLOSED:
            self.closed_at = timezone.now()
            update_fields.append('closed_at')
        self.save(update_fields=update_fields)
        return self

    def validate_reopen(self, comment, actor):
        if actor.role not in (User.Role.DISPATCHER, User.Role.ADMIN):
            raise PermissionDenied(
                'Вернуть заявку в работу может диспетчер или администратор.',
            )
        if self.status != self.Status.DONE:
            raise TicketConflict(
                'TICKET_NOT_REOPENABLE',
                'Вернуть в работу можно только выполненную заявку.',
            )
        if not self.assignee_id:
            raise TicketConflict(
                'TICKET_HAS_NO_ASSIGNEE',
                'У заявки нет исполнителя.',
            )
        if not comment.strip():
            raise ValidationError({'comment': 'При возврате заявки укажите комментарий.'})

    @transaction.atomic
    def reopen_with_comment(self, comment: str, actor):
        self.lock_for_workflow()
        comment = comment.strip()
        self.validate_reopen(comment, actor)
        TicketComment.objects.create(
            ticket=self,
            author=actor,
            comment_type=TicketComment.CommentType.PUBLIC,
            body=comment,
        )
        self.status = self.Status.IN_PROGRESS
        self.closed_at = None
        self._return_reason = comment
        self._comment_author_role = actor.role
        self.save(update_fields=['status', 'closed_at', 'updated_at'])
        return self

    @transaction.atomic
    def soft_delete(self, actor):
        self.lock_for_workflow()
        if self.requester_id != actor.id:
            raise PermissionDenied('Удалить заявку может только заявитель.')
        if self.status != self.Status.NEW:
            raise TicketConflict(
                'TICKET_NOT_NEW',
                'Удаление из рабочего процесса разрешено только для новой заявки.',
            )
        self.removed_at = timezone.now()
        self.save(update_fields=['removed_at', 'updated_at'])
        return self


class TicketComment(models.Model):
    class CommentType(models.TextChoices):
        PUBLIC = 'PUB', 'Публичный'
        INTERNAL = 'INT', 'Внутренний'
        STAFF_CHAT = 'STF', 'Сообщение внутреннего чата'

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='заявка',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ticket_comments',
        verbose_name='автор',
    )
    comment_type = models.CharField(
        'тип',
        max_length=3,
        choices=CommentType.choices,
        default=CommentType.PUBLIC,
    )
    body = models.TextField('текст')
    created_at = models.DateTimeField('создан', auto_now_add=True)
    updated_at = models.DateTimeField('обновлён', auto_now=True)
    deleted_at = models.DateTimeField('удалён', null=True, blank=True)

    class Meta:
        verbose_name = 'комментарий'
        verbose_name_plural = 'комментарии'
        ordering = ('created_at',)

    def __str__(self) -> str:
        return self.body[:50]
