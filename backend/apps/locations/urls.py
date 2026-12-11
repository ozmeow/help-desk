from django.urls import path

from .views import BuildingListView, FloorListView, RoomListView

urlpatterns = [
    path('reference/buildings', BuildingListView.as_view(), name='building-list'),
    path(
        'reference/buildings/<uuid:building_id>/floors',
        FloorListView.as_view(),
        name='floor-list',
    ),
    path(
        'reference/floors/<uuid:floor_id>/rooms',
        RoomListView.as_view(),
        name='room-list',
    ),
]
