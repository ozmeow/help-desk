from unittest.mock import patch

from django.core import mail
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Room
from apps.notifications.models import Notification
from apps.catalog.models import Category
from apps.tickets.models import Ticket


class AssignmentNotificationTests(APITestCase):
    def setUp(self):
        self.requester = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            role=User.Role.REQUESTER,
        )
        self.assignee = User.objects.create_user(
            username='worker',
            email='assignee@example.ru',
            password='pass12345',
            first_name='Олег',
            last_name='Сидоров',
            role=User.Role.ASSIGNEE,
        )
        building = Building.objects.create(name='Тестовый корпус', code='TEST-N')
        floor = Floor.objects.create(name='1', code='1', building=building)
        room = Room.objects.create(name='101', code='101', floor=floor)
        self.ticket = Ticket.objects.create(
            requester=self.requester,
            room=room,
            category=Category.objects.get(code='ELECTRO'),
            title='Не работает свет',
            description='Лампы мигают вечером',
        )
        self.url = reverse('notification-list')

    def _assign(self):
        self.ticket.assignee = self.assignee
        self.ticket.status = Ticket.Status.ASSIGNED
        with self.captureOnCommitCallbacks(execute=True):
            self.ticket.save()

    def test_assignment_notifies_requester_and_assignee(self):
        self._assign()

        notifications = Notification.objects.filter(ticket=self.ticket)
        self.assertEqual(notifications.count(), 2)
        self.assertEqual(
            set(notifications.values_list('recipient_id', flat=True)),
            {self.requester.id, self.assignee.id},
        )
        requester_note = notifications.get(recipient=self.requester)
        assignee_note = notifications.get(recipient=self.assignee)
        self.assertEqual(requester_note.event_type, Notification.EventType.TICKET_ASSIGNED)
        self.assertNotIn('Сидоров', requester_note.body)
        self.assertNotIn(self.assignee.email, requester_note.body)
        self.assertNotIn(str(self.ticket.id), requester_note.body)
        self.assertIn(self.ticket.code, requester_note.body)
        self.assertIn(self.ticket.title, requester_note.body)
        self.assertEqual(
            requester_note.body,
            f'Ваша заявка {self.ticket.code} «{self.ticket.title}» назначена исполнителю.',
        )
        self.assertIn('назначили', assignee_note.body.lower())
        self.assertIn(self.ticket.code, assignee_note.body)
        self.assertIn(self.ticket.title, assignee_note.body)
        self.assertEqual(len(mail.outbox), 2)
        recipients = {message.to[0] for message in mail.outbox}
        self.assertEqual(recipients, {self.requester.email, self.assignee.email})

    def test_each_user_sees_only_own_notifications(self):
        self._assign()

        self.client.force_authenticate(user=self.requester)
        requester_response = self.client.get(self.url)
        self.assertEqual(requester_response.status_code, 200)
        self.assertEqual(requester_response.data['total'], 1)
        self.assertEqual(
            str(requester_response.data['items'][0]['ticket_id']),
            str(self.ticket.id),
        )
        self.assertNotIn('Сидоров', requester_response.data['items'][0]['body'])

        self.client.force_authenticate(user=self.assignee)
        assignee_response = self.client.get(self.url)
        self.assertEqual(assignee_response.status_code, 200)
        self.assertEqual(assignee_response.data['total'], 1)
        self.assertEqual(
            assignee_response.data['items'][0]['event_type'],
            'TICKET_ASSIGNED',
        )

    def test_notifications_require_auth(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_saving_same_assignee_does_not_duplicate(self):
        self._assign()
        with self.captureOnCommitCallbacks(execute=True):
            self.ticket.save()
        self.assertEqual(Notification.objects.filter(ticket=self.ticket).count(), 2)

    def test_new_ticket_notifies_dispatcher_to_assign(self):
        dispatcher = User.objects.create_user(
            username='dispatcher',
            email='dispatcher@example.ru',
            password='pass12345',
            first_name='Дарья',
            last_name='Диспетчерова',
            role=User.Role.DISPATCHER,
        )
        with self.captureOnCommitCallbacks(execute=True):
            ticket = Ticket.objects.create(
                requester=self.requester,
                room=self.ticket.room,
                category=self.ticket.category,
                title='Протекает кран',
                description='Лужи на полу у раковины',
            )

        notes = Notification.objects.filter(
            ticket=ticket,
            recipient=dispatcher,
            event_type=Notification.EventType.TICKET_NEEDS_ASSIGNMENT,
        )
        self.assertEqual(notes.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [dispatcher.email])

        self.client.force_authenticate(user=dispatcher)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['items'][0]['event_type'], 'TICKET_NEEDS_ASSIGNMENT')

    def test_email_failure_does_not_block_assignment(self):
        with patch(
            'apps.notifications.notify.send_mail',
            side_effect=OSError('smtp down'),
        ):
            self._assign()

        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assignee_id, self.assignee.id)
        self.assertEqual(Notification.objects.filter(ticket=self.ticket).count(), 2)
