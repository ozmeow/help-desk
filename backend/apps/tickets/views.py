import uuid

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Prefetch
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.roles import can_view_all_tickets

from .exceptions import TicketConflict
from .models import Ticket, TicketComment
from .pagination import TicketPageNumberPagination
from .workflow import can_use_internal_chat
from .serializers import (
    API_STATUSES,
    AssignTicketSerializer,
    ChangePrioritySerializer,
    ChangeStatusSerializer,
    CreateCommentRequestSerializer,
    CreateTicketRequestSerializer,
    PublicCommentSerializer,
    ReopenTicketSerializer,
    TicketConflictSerializer,
    TicketDetailSerializer,
    TicketSerializer,
)


COMMENT_CHANNEL = OpenApiParameter(
    'channel', str, OpenApiParameter.QUERY, enum=['public', 'internal'], default='public',
    description='Общий чат доступен по умолчанию. Внутренний чат — после назначения, для диспетчера, администратора и текущего исполнителя.',
)


def conflict_response(code: str, message: str) -> Response:
    return Response(
        {
            'code': code,
            'message': message,
            'details': {},
            'trace_id': str(uuid.uuid4()),
        },
        status=status.HTTP_409_CONFLICT,
    )


@extend_schema(tags=['Tickets'])
@extend_schema_view(
    list=extend_schema(
        summary='Список заявок',
        parameters=[
            OpenApiParameter(
                name='status',
                description=(
                    'Фильтр: NEW, ASSIGNED, IN_PROGRESS, DONE, CLOSED, POSTPONED.'
                ),
                required=False,
                type=str,
                enum=API_STATUSES,
            ),
        ],
    ),
    retrieve=extend_schema(summary='Заявка', responses=TicketDetailSerializer),
    create=extend_schema(
        summary='Создать заявку',
        request=CreateTicketRequestSerializer,
        responses={201: TicketSerializer},
        examples=[
            OpenApiExample(
                'Обслуживание',
                value={
                    'ticket_type_id': 2,
                    'category_id': '00000000-0000-0000-0000-000000000001',
                    'room_id': '00000000-0000-0000-0000-000000000002',
                    'title': 'Заменить лампы по графику',
                    'description': 'Плановая замена в лектории',
                    'priority': 'NORMAL',
                },
                request_only=True,
            ),
            OpenApiExample(
                'Аварийная',
                value={
                    'ticket_type_id': 1,
                    'category_id': '00000000-0000-0000-0000-000000000001',
                    'room_id': '00000000-0000-0000-0000-000000000002',
                    'title': 'Искрит щиток',
                    'description': 'Пахнет гарью у щитка на 1 этаже',
                },
                request_only=True,
            ),
        ],
    ),
    destroy=extend_schema(
        summary='Логически удалить заявку (только заявитель, статус NEW)',
        responses={204: None, 409: TicketConflictSerializer},
    ),
)
class TicketViewSet(viewsets.ModelViewSet):
    permission_classes = (IsAuthenticated,)
    pagination_class = TicketPageNumberPagination
    http_method_names = ['get', 'post', 'delete', 'head', 'options']
    lookup_value_regex = (
        '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-'
        '[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
    )

    def get_queryset(self):
        user = self.request.user
        queryset = Ticket.objects.filter(removed_at__isnull=True).select_related(
            'room',
            'requester',
            'category',
            'assignee',
        )
        if self.action in ('retrieve', 'assign', 'change_status', 'change_priority', 'reopen'):
            queryset = queryset.select_related('room__floor__building').prefetch_related(
                Prefetch(
                    'comments',
                    queryset=TicketComment.objects.filter(
                        comment_type=TicketComment.CommentType.PUBLIC,
                        deleted_at__isnull=True,
                    ).select_related('author'),
                    to_attr='_public_comments',
                ),
            )
        if can_view_all_tickets(user):
            pass
        elif user.role == User.Role.ASSIGNEE:
            queryset = queryset.filter(assignee=user)
        else:
            queryset = queryset.filter(requester=user)

        raw_status = self.request.query_params.get('status')
        if not raw_status:
            return queryset
        mapped = Ticket.STATUS_FROM_QUERY.get(raw_status)
        if mapped is None:
            raise ValidationError({'status': ['Недопустимый статус.']})
        return queryset.filter(status=mapped)

    def get_serializer_class(self):
        if self.action == 'create':
            return CreateTicketRequestSerializer
        if self.action == 'assign':
            return AssignTicketSerializer
        if self.action == 'change_status':
            return ChangeStatusSerializer
        if self.action == 'change_priority':
            return ChangePrioritySerializer
        if self.action == 'reopen':
            return ReopenTicketSerializer
        if self.action == 'comments':
            return CreateCommentRequestSerializer
        if self.action == 'retrieve':
            return TicketDetailSerializer
        return TicketSerializer

    def _ticket_payload(self, ticket):
        return TicketDetailSerializer(
            ticket,
            context={'request': self.request},
        ).data

    def _run(self, action):
        try:
            return action()
        except TicketConflict as exc:
            return conflict_response(exc.code, exc.message)
        except Ticket.DoesNotExist as exc:
            raise NotFound() from exc
        except DjangoPermissionDenied as exc:
            raise PermissionDenied(detail=str(exc)) from exc
        except DjangoValidationError as exc:
            raise ValidationError(exc.message_dict) from exc

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = serializer.save(
            requester=request.user,
            status=Ticket.Status.NEW,
        )
        return Response(
            TicketSerializer(ticket).data,
            status=status.HTTP_201_CREATED,
        )

    def retrieve(self, request, *args, **kwargs):
        ticket = self.get_object()
        return Response(self._ticket_payload(ticket))

    @extend_schema(
        methods=['GET'],
        summary='Комментарии заявки',
        parameters=[COMMENT_CHANNEL],
        responses=PublicCommentSerializer(many=True),
    )
    @extend_schema(
        methods=['POST'],
        summary='Добавить комментарий',
        parameters=[COMMENT_CHANNEL],
        request=CreateCommentRequestSerializer,
        responses={201: PublicCommentSerializer},
    )
    @action(detail=True, methods=['get', 'post'], url_path='comments', pagination_class=None)
    def comments(self, request, pk=None):
        ticket = self.get_object()
        channel = request.query_params.get('channel', 'public')
        if channel not in ('public', 'internal'):
            raise ValidationError({'channel': 'Выберите общий или внутренний чат.'})
        internal = channel == 'internal'
        if internal and not can_use_internal_chat(request.user, ticket):
            raise PermissionDenied('Внутренний чат недоступен.')
        if request.method == 'POST':
            serializer = CreateCommentRequestSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            def save_comment():
                comment = ticket.add_comment(serializer.validated_data['body'], request.user, internal=internal)
                return Response(PublicCommentSerializer(comment).data, status=status.HTTP_201_CREATED)

            return self._run(save_comment)

        comments = ticket.comments.filter(
            comment_type=TicketComment.CommentType.STAFF_CHAT if internal else TicketComment.CommentType.PUBLIC,
            deleted_at__isnull=True, ticket__removed_at__isnull=True,
        ).select_related('author').order_by('created_at', 'pk')
        if internal and request.user.role == User.Role.ASSIGNEE:
            comments = comments.filter(ticket__assignee_id=request.user.pk)
        return Response(PublicCommentSerializer(comments, many=True).data)

    @extend_schema(
        summary='Назначить исполнителя',
        description=(
            'Только диспетчер или администратор. '
            'id исполнителя возьмите из GET /api/v1/reference/assignees.'
        ),
        request=AssignTicketSerializer,
        responses={200: TicketDetailSerializer, 409: TicketConflictSerializer},
        examples=[
            OpenApiExample(
                'Назначить',
                value={'assignee_id': '00000000-0000-0000-0000-000000000001'},
                request_only=True,
            ),
        ],
    )
    @action(detail=True, methods=['post'], url_path='assign')
    def assign(self, request, pk=None):
        ticket = self.get_object()
        serializer = AssignTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        def _assign():
            ticket.assign_to(serializer.validated_data['assignee'], request.user)
            return Response(self._ticket_payload(ticket))

        return self._run(_assign)

    @extend_schema(
        summary='Изменить приоритет',
        description='Диспетчер или администратор может изменить приоритет до передачи заявки на приёмку.',
        request=ChangePrioritySerializer,
        responses={200: TicketDetailSerializer, 409: TicketConflictSerializer},
    )
    @action(detail=True, methods=['post'], url_path='priority')
    def change_priority(self, request, pk=None):
        ticket = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        def save_priority():
            ticket.change_priority(serializer.validated_data['priority'], request.user)
            return Response(self._ticket_payload(ticket))

        return self._run(save_priority)

    @extend_schema(
        summary='Сменить статус',
        request=ChangeStatusSerializer,
        responses={200: TicketDetailSerializer, 409: TicketConflictSerializer},
        examples=[
            OpenApiExample(
                'В работу',
                value={'status': 'IN_PROGRESS'},
                request_only=True,
            ),
            OpenApiExample(
                'Выполнена',
                value={'status': 'DONE', 'comment': 'Лампы заменены'},
                request_only=True,
            ),
        ],
    )
    @action(detail=True, methods=['post'], url_path='status')
    def change_status(self, request, pk=None):
        ticket = self.get_object()
        serializer = ChangeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        def _status():
            ticket.apply_status(
                serializer.validated_data['status'],
                request.user,
                comment=serializer.validated_data.get('comment', ''),
            )
            return Response(self._ticket_payload(ticket))

        return self._run(_status)

    @extend_schema(
        summary='Вернуть заявку из DONE',
        request=ReopenTicketSerializer,
        responses={200: TicketDetailSerializer, 409: TicketConflictSerializer},
        examples=[
            OpenApiExample(
                'Переоткрыть',
                value={'comment': 'Проверить повторно'},
                request_only=True,
            ),
        ],
    )
    @action(detail=True, methods=['post'], url_path='reopen')
    def reopen(self, request, pk=None):
        ticket = self.get_object()
        serializer = ReopenTicketSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        def _reopen():
            ticket.reopen_with_comment(
                serializer.validated_data['comment'],
                request.user,
            )
            return Response(self._ticket_payload(ticket))

        return self._run(_reopen)

    def destroy(self, request, *args, **kwargs):
        ticket = self.get_object()

        def _delete():
            ticket.soft_delete(request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)

        return self._run(_delete)
