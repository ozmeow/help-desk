from django.db import models

from apps.accounts.models import User
from apps.accounts.roles import can_assign_tickets
from apps.tickets.models import Ticket

Role = User.Role
Status = Ticket.Status


class TicketAction(models.TextChoices):
    COMMENT = 'COMMENT'
    INTERNAL_COMMENT = 'INTERNAL_COMMENT'
    ASSIGN = 'ASSIGN'
    SET_PRIORITY = 'SET_PRIORITY'
    START = 'START'
    FINISH = 'FINISH'
    POSTPONE = 'POSTPONE'
    RESUME = 'RESUME'
    CLOSE = 'CLOSE'
    REOPEN = 'REOPEN'


PRIORITY_OPEN_STATUSES = (Status.NEW, Status.ASSIGNED, Status.IN_PROGRESS, Status.POSTPONED)

ASSIGNEE_ROLES = {Role.ASSIGNEE}
DISPATCH_ROLES = {Role.DISPATCHER, Role.ADMIN}
WORK_ROLES = ASSIGNEE_ROLES | DISPATCH_ROLES
TRANSITIONS = {
    (Status.ASSIGNED, Status.IN_PROGRESS): (TicketAction.START, ASSIGNEE_ROLES),
    (Status.IN_PROGRESS, Status.DONE): (TicketAction.FINISH, ASSIGNEE_ROLES),
    (Status.IN_PROGRESS, Status.POSTPONED): (TicketAction.POSTPONE, WORK_ROLES),
    (Status.POSTPONED, Status.IN_PROGRESS): (TicketAction.RESUME, WORK_ROLES),
    (Status.DONE, Status.CLOSED): (TicketAction.CLOSE, DISPATCH_ROLES),
    (Status.DONE, Status.IN_PROGRESS): (TicketAction.REOPEN, DISPATCH_ROLES),
}


def parse_status(raw: str | None) -> str | None:
    if not raw:
        return None
    return Ticket.STATUS_FROM_QUERY.get(raw)


def can_apply_status(user, ticket, new_status: str) -> bool:
    transition = TRANSITIONS.get((ticket.status, new_status))
    if not transition or user.role not in transition[1]:
        return False
    if user.role == Role.ASSIGNEE and ticket.assignee_id != user.id:
        return False
    return True


def can_comment(user, ticket):
    return can_assign_tickets(user) or (
        user.role == Role.ASSIGNEE and ticket.assignee_id == user.id
    ) or (user.role == Role.REQUESTER and ticket.requester_id == user.id)


def can_use_internal_chat(user, ticket):
    return bool(ticket.assignee_id) and (
        can_assign_tickets(user) or (user.role == Role.ASSIGNEE and ticket.assignee_id == user.pk)
    )


def available_actions(user, ticket):
    if not getattr(user, 'is_authenticated', False) or ticket.removed_at:
        return []
    actions = []
    if can_comment(user, ticket):
        actions.append(TicketAction.COMMENT)
    if can_use_internal_chat(user, ticket):
        actions.append(TicketAction.INTERNAL_COMMENT)
    if can_assign_tickets(user):
        if ticket.status in (Status.NEW, Status.ASSIGNED):
            actions.append(TicketAction.ASSIGN)
        if ticket.status in PRIORITY_OPEN_STATUSES:
            actions.append(TicketAction.SET_PRIORITY)
    for (source, target), (action, _) in TRANSITIONS.items():
        if ticket.status != source or not can_apply_status(user, ticket, target):
            continue
        if action == TicketAction.POSTPONE and ticket.ticket_kind == Ticket.TicketKind.EMERGENCY:
            continue
        if action == TicketAction.REOPEN and not ticket.assignee_id:
            continue
        actions.append(action)
    return actions
