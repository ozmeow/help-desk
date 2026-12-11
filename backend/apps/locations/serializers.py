from rest_framework import serializers

from .models import Building, Floor, Room


class BuildingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Building
        fields = ['id', 'code', 'name']
        read_only_fields = fields


class FloorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Floor
        fields = ['id', 'code', 'name', 'building_id']
        read_only_fields = fields


class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ['id', 'code', 'name', 'floor_id']
        read_only_fields = fields
