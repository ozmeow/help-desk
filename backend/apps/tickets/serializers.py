from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.roles import can_view_all_tickets
from apps.accounts.serializers import ROLE_NAME_TO_VALUE
from apps.catalog.models import Category
from apps.locations.models import Room
from apps.tickets.models import Ticket, TicketComment
from apps.tickets.workflow import TicketAction, available_actions


API_STATUSES = tuple(Ticket.STATUS_TO_API.values())


class TicketChoiceField(serializers.ChoiceField):
    """Expose public names in JSON and accept existing short codes on input."""

    def __init__(self, names, codes, **kwargs):
        self.names = names
        self.codes = codes
        super().__init__(choices=names.values(), **kwargs)

    def to_internal_value(self, value):
        if isinstance(value, str):
            value = value.strip()
            value = self.names.get(value, value)
        return self.codes[super().to_internal_value(value)]

    def to_representation(self, value):
        return self.names.get(value, value)


class RoomIdField(serializers.PrimaryKeyRelatedField):
    def __init__(self, **kwargs):
        kwargs.setdefault('source', 'room')
        kwargs.setdefault(
            'queryset',
            Room.objects.filter(
                is_active=True,
                floor__is_active=True,
                floor__building__is_active=True,
            ),
        )
        super().__init__(**kwargs)


@extend_schema_serializer(deprecate_fields=['template_id'])
class CreateTicketRequestSerializer(serializers.Serializer):
    ticket_type_id = serializers.IntegerField(
        help_text='1 — аварийная, 2 — обслуживание. Список: GET /reference/ticket-types.',
    )
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        source='category',
        help_text='Категория из GET /reference/categories.',
    )
    room_id = RoomIdField()
    title = serializers.CharField(min_length=1, max_length=200)
    description = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=10000,
        default='',
    )
    priority = TicketChoiceField(
        Ticket.PRIORITY_TO_API, Ticket.PRIORITY_FROM_API,
        required=False,
        error_messages={'invalid_choice': 'Недопустимый приоритет.'},
        help_text='LOW, NORMAL или HIGH. Если не указан: обслуживание — NORMAL, авария — HIGH.',
    )
    template_id = serializers.UUIDField(
        required=False, allow_null=True, help_text='Поле совместимости. Сервер пропускает переданное значение.',
    )

    def validate_ticket_type_id(self, value):
        from apps.catalog.models import TicketType

        if not TicketType.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError('Неизвестный тип заявки.')
        return value

    def create(self, validated_data):
        from apps.catalog.models import TicketType

        validated_data.pop('template_id', None)
        type_id = validated_data.pop('ticket_type_id')
        ticket_type = TicketType.objects.get(pk=type_id)
        if 'priority' not in validated_data:
            validated_data['priority'] = (
                Ticket.Priority.HIGH
                if ticket_type.code == Ticket.TicketKind.EMERGENCY
                else Ticket.Priority.NORMAL
            )
        return Ticket.objects.create(
            ticket_kind=ticket_type.code,
            **validated_data,
        )


class TicketRequesterSerializer(serializers.ModelSerializer):
    phone = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'phone']
        read_only_fields = fields

    def get_phone(self, user: User) -> str | None:
        return user.phone or None


class TicketSerializer(serializers.ModelSerializer):
    ticket_type_id = serializers.SerializerMethodField()
    current_status = TicketChoiceField(
        Ticket.STATUS_TO_API, Ticket.STATUS_FROM_QUERY, source='status', read_only=True,
    )
    status = TicketChoiceField(Ticket.STATUS_TO_API, Ticket.STATUS_FROM_QUERY, read_only=True)
    priority = TicketChoiceField(Ticket.PRIORITY_TO_API, Ticket.PRIORITY_FROM_API, read_only=True)
    requester = TicketRequesterSerializer(required=False)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = Ticket
        fields = [
            'id',
            'code',
            'requester_id',
            'room_id',
            'category_id',
            'ticket_type_id',
            'title',
            'description',
            'current_status',
            'status',
            'priority',
            'requester',
            'assignee_id',
            'created_at',
            'updated_at',
            'closed_at',
        ]
        read_only_fields = fields

    def get_ticket_type_id(self, instance: Ticket) -> int:
        return Ticket.TYPE_ID_BY_KIND[instance.ticket_kind]

    def to_representation(self, instance: Ticket) -> dict:
        data = super().to_representation(instance)
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not getattr(user, 'is_authenticated', False):
            user = None
        if not can_view_all_tickets(user):
            data.pop('assignee_id')
            if getattr(user, 'role', None) != User.Role.ASSIGNEE or instance.assignee_id != user.id:
                data.pop('requester')
        return data


class PublicCommentSerializer(serializers.ModelSerializer):
    author_user_id = serializers.UUIDField(source='author_id', read_only=True)
    author_role = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ChoiceField(choices=list(ROLE_NAME_TO_VALUE)))
    def get_author_role(self, obj):
        return User.Role(obj.author.role).name

    class Meta:
        model = TicketComment
        fields = ['id', 'ticket_id', 'author_user_id', 'author_role', 'body', 'created_at']
        read_only_fields = fields


class CreateCommentRequestSerializer(serializers.Serializer):
    body = serializers.CharField(min_length=1, max_length=5000)


class AssignTicketSerializer(serializers.Serializer):
    assignee_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=User.Role.ASSIGNEE, is_active=True),
        source='assignee',
    )


class ChangeStatusSerializer(serializers.Serializer):
    status = TicketChoiceField(
        Ticket.STATUS_TO_API, Ticket.STATUS_FROM_QUERY,
        error_messages={'invalid_choice': 'Недопустимый статус.'},
    )
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
        default='',
        help_text='При переходе в DONE обязателен комментарий о выполненной работе.',
    )

    def validate(self, attrs):
        comment = (attrs.get('comment') or '').strip()
        attrs['comment'] = comment
        if attrs['status'] == Ticket.Status.DONE and not comment:
            raise serializers.ValidationError(
                {'comment': 'При выполнении заявки укажите комментарий.'},
            )
        return attrs


class ReopenTicketSerializer(serializers.Serializer):
    comment = serializers.CharField(min_length=1, max_length=5000)


class ChangePrioritySerializer(serializers.Serializer):
    priority = TicketChoiceField(
        Ticket.PRIORITY_TO_API, Ticket.PRIORITY_FROM_API,
        error_messages={'invalid_choice': 'Недопустимый приоритет.'},
    )


class TicketConflictSerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.DictField()
    trace_id = serializers.UUIDField()


class AssigneeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name']
        read_only_fields = fields


class TicketDetailSerializer(TicketSerializer):
    location_label = serializers.StringRelatedField(source='room')
    public_comments = serializers.SerializerMethodField()
    available_actions = serializers.SerializerMethodField()

    class Meta(TicketSerializer.Meta):
        fields = [*TicketSerializer.Meta.fields, 'location_label', 'public_comments', 'available_actions']
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.ChoiceField(choices=TicketAction.choices)))
    def get_available_actions(self, obj):
        request = self.context.get('request')
        return available_actions(getattr(request, 'user', None), obj)

    @extend_schema_field(PublicCommentSerializer(many=True))
    def get_public_comments(self, obj: Ticket) -> list[dict]:
        comments = getattr(obj, '_public_comments', None)
        if comments is None:
            comments = obj.comments.filter(
                comment_type=TicketComment.CommentType.PUBLIC,
                deleted_at__isnull=True,
            ).select_related('author')
        return PublicCommentSerializer(comments, many=True).data
