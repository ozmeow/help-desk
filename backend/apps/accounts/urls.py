from django.urls import path

from .views import MeView, UserListView, UserRoleView

urlpatterns = [
    path('me', MeView.as_view(), name='me'),
    path('users', UserListView.as_view(), name='user-list'),
    path('users/<uuid:user_id>', UserRoleView.as_view(), name='user-role'),
]
