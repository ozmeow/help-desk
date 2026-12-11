from drf_spectacular.utils import extend_schema
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Building, Floor
from .serializers import BuildingSerializer, FloorSerializer, RoomSerializer


class BuildingListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=BuildingSerializer(many=True))
    def get(self, request):
        buildings = Building.objects.filter(is_active=True)
        return Response(BuildingSerializer(buildings, many=True).data)


class FloorListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=FloorSerializer(many=True))
    def get(self, request, building_id):
        building = get_object_or_404(Building, pk=building_id, is_active=True)
        floors = building.floors.filter(is_active=True)
        return Response(FloorSerializer(floors, many=True).data)


class RoomListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=RoomSerializer(many=True))
    def get(self, request, floor_id):
        floor = get_object_or_404(
            Floor.objects.select_related('building'),
            pk=floor_id,
            is_active=True,
            building__is_active=True,
        )
        rooms = floor.rooms.filter(is_active=True)
        return Response(RoomSerializer(rooms, many=True).data)
