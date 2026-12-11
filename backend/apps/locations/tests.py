from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Room
from apps.tickets.models import Ticket


class ReferenceApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            role=User.Role.REQUESTER,
        )
        self.client.force_authenticate(user=self.user)
        self.building = Building.objects.create(
            name='Тестовый корпус',
            code='TEST-A',
        )
        self.floor = Floor.objects.create(
            name='1',
            code='1',
            building=self.building,
        )
        self.room = Room.objects.create(
            name='101',
            code='101',
            floor=self.floor,
        )
        Building.objects.create(name='Скрытый', code='HIDDEN', is_active=False)

    def test_ticket_types(self):
        response = self.client.get(reverse('ticket-type-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            [
                {'id': 1, 'code': Ticket.TicketKind.EMERGENCY, 'name': 'Аварийная'},
                {'id': 2, 'code': Ticket.TicketKind.SERVICE, 'name': 'Обслуживание'},
            ],
        )

    def test_categories(self):
        categories = self.client.get(reverse('category-list'))
        self.assertEqual(categories.status_code, 200)
        electro = next(item for item in categories.data if item['code'] == 'ELECTRO')
        self.assertEqual(electro['name'], 'Электроснабжение')
        self.assertEqual(len(categories.data), 11)

    def test_buildings_floors_rooms(self):
        buildings = self.client.get(reverse('building-list'))
        self.assertEqual(buildings.status_code, 200)
        codes = {item['code'] for item in buildings.data}
        self.assertIn('TEST-A', codes)
        self.assertNotIn('HIDDEN', codes)

        building = next(item for item in buildings.data if item['code'] == 'TEST-A')
        floors = self.client.get(reverse('floor-list', args=[building['id']]))
        self.assertEqual(floors.status_code, 200)
        self.assertEqual(len(floors.data), 1)
        self.assertEqual(floors.data[0]['code'], '1')
        self.assertEqual(floors.data[0]['name'], '1')

        rooms = self.client.get(reverse('room-list', args=[floors.data[0]['id']]))
        self.assertEqual(rooms.status_code, 200)
        self.assertEqual(len(rooms.data), 1)
        self.assertEqual(rooms.data[0]['code'], '101')
        self.assertEqual(rooms.data[0]['name'], '101')
