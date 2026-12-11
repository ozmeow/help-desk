import logging

from django.conf import settings
from django.core.mail import send_mail

from apps.accounts.models import User
from apps.tickets.models import Ticket, TicketComment

from .models import Notification

logger = logging.getLogger(__name__)

STATUS_PHRASE = {
    Ticket.Status.IN_PROGRESS: 'принята в работу',
    Ticket.Status.DONE: 'выполнена',
    Ticket.Status.CLOSED: 'закрыта',
    Ticket.Status.POSTPONED: 'отложена',
    Ticket.Status.ASSIGNED: 'назначена исполнителю',
    Ticket.Status.NEW: 'создана',
}

STATUS_TITLE = {
    Ticket.Status.IN_PROGRESS: 'Заявка принята в работу',
    Ticket.Status.DONE: 'Заявка выполнена',
    Ticket.Status.CLOSED: 'Заявка закрыта',
    Ticket.Status.POSTPONED: 'Заявка отложена',
    Ticket.Status.ASSIGNED: 'Заявка назначена',
}

COMMENT_FROM = {
    User.Role.ASSIGNEE: 'исполнителя',
    User.Role.REQUESTER: 'заявителя',
    User.Role.DISPATCHER: 'диспетчера',
    User.Role.ADMIN: 'администратора',
    User.Role.AHO_HEAD: 'руководителя АХО',
}


def _ticket_label(ticket: Ticket) -> str:
    return f'{ticket.code} «{ticket.title}»'


def _comment_from(role: str) -> str:
    return COMMENT_FROM.get(role, 'пользователя')


def _with_comment(body: str, comment: str, author_role: str) -> str:
    if not comment:
        return body
    return f'{body} Комментарий {_comment_from(author_role)}: {comment}'


def notify_dispatchers_ticket_created(ticket_id) -> None:
    ticket = Ticket.objects.get(pk=ticket_id)
    dispatchers = User.objects.filter(
        role=User.Role.DISPATCHER,
        is_active=True,
    )
    for dispatcher in dispatchers:
        emergency = ticket.ticket_kind == Ticket.TicketKind.EMERGENCY
        kind_label = 'Аварийная заявка' if emergency else 'Новая заявка'
        _create_and_email(
            recipient=dispatcher,
            ticket=ticket,
            event_type=Notification.EventType.TICKET_NEEDS_ASSIGNMENT,
            title=(
                'Аварийная заявка: назначьте исполнителя'
                if emergency
                else 'Нужно назначить исполнителя'
            ),
            body=(
                f'{kind_label} {_ticket_label(ticket)}. '
                f'Назначьте исполнителя.\n'
                f'{ticket.description[:500]}'
            ).strip(),
        )


def notify_ticket_assigned(ticket_id) -> None:
    ticket = Ticket.objects.select_related('requester', 'assignee').get(pk=ticket_id)
    if not ticket.assignee_id:
        return

    _create_and_email(
        recipient=ticket.assignee,
        ticket=ticket,
        event_type=Notification.EventType.TICKET_ASSIGNED,
        title='Вам назначили заявку',
        body=(
            f'Вам назначили заявку {_ticket_label(ticket)}.\n'
            f'{ticket.description[:500]}'
        ).strip(),
    )
    if ticket.requester_id == ticket.assignee_id:
        return
    _create_and_email(
        recipient=ticket.requester,
        ticket=ticket,
        event_type=Notification.EventType.TICKET_ASSIGNED,
        title='Ваша заявка назначена',
        body=f'Ваша заявка {_ticket_label(ticket)} назначена исполнителю.',
    )


def notify_status_changed(
    ticket_id,
    new_status: str,
    comment: str = '',
    author_role: str = '',
    *,
    reopened: bool = False,
) -> None:
    ticket = Ticket.objects.select_related('requester').get(pk=ticket_id)
    if reopened:
        phrase = 'переоткрыта'
        title = 'Заявка переоткрыта'
    else:
        phrase = STATUS_PHRASE.get(new_status, new_status)
        title = STATUS_TITLE.get(new_status, 'Статус заявки изменён')
    body = _with_comment(
        f'Заявка {_ticket_label(ticket)} {phrase}.',
        comment,
        author_role,
    )
    _create_and_email(
        recipient=ticket.requester,
        ticket=ticket,
        event_type=Notification.EventType.TICKET_STATUS_CHANGED,
        title=title,
        body=body,
    )


def notify_ticket_returned(ticket_id, reason: str, author_role: str = '') -> None:
    ticket = Ticket.objects.select_related('assignee').get(pk=ticket_id)
    if not ticket.assignee_id:
        return
    body = _with_comment(
        f'Заявка {_ticket_label(ticket)} переоткрыта.',
        reason,
        author_role or User.Role.DISPATCHER,
    )
    _create_and_email(
        recipient=ticket.assignee,
        ticket=ticket,
        event_type=Notification.EventType.TICKET_RETURNED,
        title='Заявка переоткрыта',
        body=body,
    )


def notify_public_comment(comment_id) -> None:
    comment = TicketComment.objects.select_related('author', 'ticket__requester').get(pk=comment_id)
    _create_and_email(
        recipient=comment.ticket.requester, ticket=comment.ticket,
        event_type=Notification.EventType.PUBLIC_COMMENT, title='Новый комментарий к заявке',
        body=_with_comment(_ticket_label(comment.ticket), comment.body, comment.author.role),
    )


def notify_internal_comment(comment_id) -> None:
    comment = TicketComment.objects.select_related('author', 'ticket').get(pk=comment_id)
    ticket = comment.ticket
    if ticket.removed_at or not ticket.assignee_id:
        return
    staff = User.objects.filter(is_active=True).exclude(pk=comment.author_id)
    if comment.author.role == User.Role.ASSIGNEE:
        recipients = staff.filter(role__in=(User.Role.DISPATCHER, User.Role.ADMIN))
    else:
        recipients = staff.filter(role=User.Role.ASSIGNEE, pk=ticket.assignee_id)
    for recipient in recipients:
        _create_and_email(
            recipient=recipient, ticket=ticket, event_type=Notification.EventType.INTERNAL_COMMENT,
            title='Сообщение во внутреннем чате', body=f'Откройте переписку по заявке {ticket.code}.',
        )


def _create_and_email(*, recipient, ticket, title: str, body: str, event_type: str) -> None:
    Notification.objects.create(
        recipient=recipient,
        ticket=ticket,
        event_type=event_type,
        title=title,
        body=body,
    )
    if not recipient.email:
        return
    try:
        send_mail(
            subject=title,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient.email],
            fail_silently=False,
        )
    except Exception:
        logger.exception(
            'Не удалось отправить письмо уведомления пользователю %s',
            recipient.pk,
        )
