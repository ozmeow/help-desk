from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.accounts.roles import can_assign_tickets

from .serializers import AssigneeSerializer


class AssigneeListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=AssigneeSerializer(many=True))
    def get(self, request):
        if not can_assign_tickets(request.user):
            raise PermissionDenied(
                'Список исполнителей доступен диспетчеру и администратору.',
            )
        assignees = User.objects.filter(
            role=User.Role.ASSIGNEE,
            is_active=True,
        )
        return Response(AssigneeSerializer(assignees, many=True).data)
