from django.db.models import Q
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from apps.accounts.models import User
from apps.accounts.roles import can_assign_tickets
from .models import Notification
from .pagination import NotificationPageNumberPagination
from .serializers import NotificationSerializer


class NotificationListView(generics.ListAPIView):
    permission_classes = (IsAuthenticated,)
    serializer_class = NotificationSerializer
    pagination_class = NotificationPageNumberPagination

    def get_queryset(self):
        user = self.request.user
        events = Notification.objects.filter(recipient=user).select_related('ticket')
        internal = Notification.EventType.INTERNAL_COMMENT
        if can_assign_tickets(user):
            return events.exclude(event_type=internal, ticket__removed_at__isnull=False)
        if user.role == User.Role.ASSIGNEE:
            return events.filter(~Q(event_type=internal) | Q(ticket__assignee=user, ticket__removed_at__isnull=True))
        return events.exclude(event_type=internal)
