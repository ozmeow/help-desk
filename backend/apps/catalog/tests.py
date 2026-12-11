from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.catalog.models import TicketType


class CatalogApiTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            role=User.Role.REQUESTER,
        )
        self.client.force_authenticate(user=user)

    def test_ticket_types_come_from_catalog(self):
        response = self.client.get(reverse('ticket-type-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [(item['id'], item['code']) for item in response.data],
            [(1, 'EMERGENCY'), (2, 'SERVICE')],
        )
        self.assertEqual(TicketType.objects.filter(is_active=True).count(), 2)
