from django.urls import path

from .views import CategoryListView, TicketTypeListView

urlpatterns = [
    path(
        'reference/ticket-types',
        TicketTypeListView.as_view(),
        name='ticket-type-list',
    ),
    path(
        'reference/categories',
        CategoryListView.as_view(),
        name='category-list',
    ),
]
