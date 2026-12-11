from django.contrib import admin

from .models import Building, Floor, Room


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')


@admin.register(Floor)
class FloorAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'building', 'is_active')
    list_filter = ('building', 'is_active')
    search_fields = ('code', 'name', 'building__name')


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'floor', 'is_active')
    list_filter = ('floor__building', 'is_active')
    search_fields = ('code', 'name', 'floor__name', 'floor__building__name')
