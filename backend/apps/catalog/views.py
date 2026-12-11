from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Category, TicketType
from .serializers import CategorySerializer, TicketTypeSerializer


class TicketTypeListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        tags=['Catalog'],
        summary='Типы заявок',
        description='1 — аварийная, 2 — обслуживание.',
        responses=TicketTypeSerializer(many=True),
    )
    def get(self, request):
        types = TicketType.objects.filter(is_active=True)
        return Response(TicketTypeSerializer(types, many=True).data)


class CategoryListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(
        tags=['Catalog'],
        summary='Категории заявок',
        description='id категории передаётся в POST /tickets как category_id.',
        responses=CategorySerializer(many=True),
    )
    def get(self, request):
        categories = Category.objects.filter(is_active=True)
        return Response(CategorySerializer(categories, many=True).data)
