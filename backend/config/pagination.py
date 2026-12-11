from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class HelpDeskPagination(PageNumberPagination):
    page_size = 20

    def get_paginated_response(self, data):
        return Response({
            'items': data,
            'page': self.page.number,
            'total': self.page.paginator.count,
        })

    def get_paginated_response_schema(self, schema):
        return {
            'type': 'object',
            'required': ['items', 'page', 'total'],
            'properties': {
                'items': schema,
                'page': {'type': 'integer', 'minimum': 1},
                'total': {'type': 'integer', 'minimum': 0},
            },
        }
