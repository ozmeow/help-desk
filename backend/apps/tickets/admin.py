from functools import partial

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied

from apps.accounts.models import User

from .exceptions import TicketConflict
from .models import Ticket, TicketComment
from .workflow import TRANSITIONS, available_actions


class TicketCommentInline(admin.TabularInline):
    model = TicketComment
    extra = 0
    readonly_fields = ('created_at', 'updated_at')


class TicketAdminForm(forms.ModelForm):
    assign_to = forms.ModelChoiceField(
        label='Назначить исполнителя',
        queryset=User.objects.filter(role=User.Role.ASSIGNEE, is_active=True),
        required=False,
    )
    next_status = forms.ChoiceField(
        label='Перевести в статус',
        choices=[('', 'Без перехода')] + [
            (value, label) for value, label in Ticket.Status.choices
            if value not in (Ticket.Status.NEW, Ticket.Status.ASSIGNED)
        ],
        required=False,
    )
    comment = forms.CharField(
        label='Комментарий к выполнению или возврату',
        required=False,
        max_length=5000,
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    class Meta:
        model = Ticket
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ticket = self.instance
        allowed = available_actions(self.actor, ticket) if not ticket._state.adding else []
        self.fields['next_status'].choices = [('', 'Без перехода')] + [
            (target, target.label) for (source, target), (action, _) in TRANSITIONS.items()
            if source == ticket.status and action in allowed
        ]

    def clean(self):
        data = super().clean()
        self.workflow_command = None
        ticket = self.instance
        # Django Admin holds its transaction through the parent and inline saves.
        if not ticket._state.adding:
            try:
                ticket.refresh_from_db(from_queryset=Ticket.objects.select_for_update())
            except Ticket.DoesNotExist as exc:
                raise forms.ValidationError('Заявка была удалена.') from exc
        if self.errors:
            return data

        self.priority_changed = not ticket._state.adding and 'priority' in data and data['priority'] != ticket.priority
        if self.priority_changed:
            try:
                ticket.validate_priority_change(self.actor)
            except (TicketConflict, PermissionDenied) as exc:
                self.add_error('priority', str(exc))
                return data

        assignee, status, comment = data['assign_to'], data['next_status'], data['comment']
        if not assignee and not status:
            if comment:
                self.add_error('comment', 'Выберите переход для этого комментария.')
            return data
        if ticket.removed_at or data.get('removed_at'):
            raise forms.ValidationError('Заявка удалена из рабочего процесса.')
        if assignee and status:
            self.add_error('next_status', 'Назначение само переводит заявку в статус «Назначена».')
            return data

        ticket.ticket_kind = data.get('ticket_kind', ticket.ticket_kind)
        reopening = ticket.status == Ticket.Status.DONE and status == Ticket.Status.IN_PROGRESS
        if comment and status != Ticket.Status.DONE and not reopening:
            self.add_error('comment', 'Комментарий к переходу сохраняется при выполнении или возврате.')
            return data
        try:
            if assignee:
                ticket.validate_assignment(assignee, self.actor)
                self.workflow_command = partial(ticket.assign_to, assignee, self.actor)
            elif reopening:
                ticket.validate_reopen(comment, self.actor)
                self.workflow_command = partial(ticket.reopen_with_comment, comment, self.actor)
            else:
                ticket.validate_status_change(status, self.actor, comment)
                self.workflow_command = partial(ticket.apply_status, status, self.actor, comment)
        except (TicketConflict, PermissionDenied) as exc:
            raise forms.ValidationError(str(exc)) from exc
        return data


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    form = TicketAdminForm
    list_display = (
        'code',
        'title',
        'ticket_kind',
        'category',
        'status',
        'priority',
        'requester',
        'assignee',
        'room',
        'created_at',
    )
    list_filter = ('ticket_kind', 'status', 'priority', 'removed_at')
    search_fields = ('code', 'title', 'description', 'requester__email')
    readonly_fields = ('code', 'created_at', 'updated_at', 'assignee', 'status', 'closed_at')
    inlines = (TicketCommentInline,)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form.actor = request.user
        return form

    def save_model(self, request, obj, form, change):
        if form.priority_changed:
            previous = Ticket.objects.get(pk=obj.pk)
            previous.change_priority(obj.priority, request.user)
        super().save_model(request, obj, form, change)
        if form.workflow_command:
            form.workflow_command()


@admin.register(TicketComment)
class TicketCommentAdmin(admin.ModelAdmin):
    list_display = (
        'ticket',
        'author',
        'comment_type',
        'created_at',
    )
    list_filter = ('comment_type',)
    search_fields = ('body', 'author__email')
