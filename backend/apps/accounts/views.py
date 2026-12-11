from django.contrib.auth.decorators import login_required
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.roles import can_manage_users

from .models import User
from .serializers import MeSerializer, UserAdminSerializer, UserRoleSerializer


class MeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=MeSerializer)
    def get(self, request):
        get_token(request)
        return Response(MeSerializer(request.user).data)


class UserListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=UserAdminSerializer(many=True))
    def get(self, request):
        if not can_manage_users(request.user):
            raise PermissionDenied(
                'Управлять пользователями может только администратор.',
            )
        users = User.objects.filter(is_active=True)
        return Response(UserAdminSerializer(users, many=True).data)


class UserRoleView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=UserRoleSerializer, responses=UserAdminSerializer)
    def patch(self, request, user_id):
        if not can_manage_users(request.user):
            raise PermissionDenied(
                'Управлять пользователями может только администратор.',
            )
        user = get_object_or_404(User, pk=user_id, is_active=True)
        serializer = UserRoleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user.role = serializer.validated_data['role']
        user.is_staff = user.role == User.Role.ADMIN
        user.is_superuser = user.role == User.Role.ADMIN
        user.save(update_fields=['role', 'is_staff', 'is_superuser'])
        return Response(UserAdminSerializer(user).data)


@login_required
def home(request):
    return render(request, 'home.html')
