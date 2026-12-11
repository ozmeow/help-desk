from django.urls import path
from rest_framework.routers import SimpleRouter

from .reference import AssigneeListView
from .views import TicketViewSet

router = SimpleRouter(trailing_slash=False)
router.register('tickets', TicketViewSet, basename='ticket')

urlpatterns = [
    path(
        'reference/assignees',
        AssigneeListView.as_view(),
        name='assignee-list',
    ),
    *router.urls,
]
