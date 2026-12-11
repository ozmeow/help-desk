from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.tickets.models import Ticket

from .notify import (
    notify_dispatchers_ticket_created,
    notify_status_changed,
    notify_ticket_assigned,
    notify_ticket_returned,
)


@receiver(pre_save, sender=Ticket)
def remember_previous_ticket_fields(sender, instance, **kwargs):
    if not instance.pk:
        instance._previous_assignee_id = None
        instance._previous_status = None
        return
    previous = (
        Ticket.objects.filter(pk=instance.pk)
        .values('assignee_id', 'status')
        .first()
    )
    instance._previous_assignee_id = previous['assignee_id'] if previous else None
    instance._previous_status = previous['status'] if previous else None


@receiver(post_save, sender=Ticket)
def notify_on_ticket_save(sender, instance, created, **kwargs):
    ticket_id = instance.pk
    if created:
        transaction.on_commit(
            lambda: notify_dispatchers_ticket_created(ticket_id),
        )
        return

    previous_assignee_id = getattr(instance, '_previous_assignee_id', None)
    previous_status = getattr(instance, '_previous_status', None)
    assignee_changed = (
        instance.assignee_id
        and instance.assignee_id != previous_assignee_id
    )
    status_changed = (
        previous_status is not None
        and instance.status != previous_status
    )

    if assignee_changed:
        transaction.on_commit(lambda: notify_ticket_assigned(ticket_id))

    if not status_changed or assignee_changed:
        return

    api_status = instance.status
    returned = (
        previous_status == Ticket.Status.DONE
        and instance.status == Ticket.Status.IN_PROGRESS
    )
    author_role = getattr(instance, '_comment_author_role', '')
    if returned:
        reason = getattr(instance, '_return_reason', '')
        transaction.on_commit(
            lambda reason=reason, author_role=author_role: notify_ticket_returned(
                ticket_id,
                reason,
                author_role,
            ),
        )
        comment = reason
    else:
        comment = getattr(instance, '_status_comment', '') if api_status == Ticket.Status.DONE else ''
    transaction.on_commit(
        lambda api_status=api_status, comment=comment, author_role=author_role, returned=returned: (
            notify_status_changed(
                ticket_id,
                api_status,
                comment,
                author_role,
                reopened=returned,
            )
        ),
    )
