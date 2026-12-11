from unittest.mock import patch

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Room
from apps.catalog.models import Category
from apps.tickets.exceptions import TicketConflict
from apps.tickets.models import Ticket, TicketComment


class TicketApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='ivan',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            role=User.Role.REQUESTER,
        )
        self.other = User.objects.create_user(
            username='other',
            email='other@example.ru',
            password='pass12345',
            first_name='Пётр',
            last_name='Петров',
            role=User.Role.REQUESTER,
        )
        building = Building.objects.create(name='Тестовый корпус', code='TEST-A')
        floor = Floor.objects.create(name='1', code='1', building=building)
        self.room = Room.objects.create(name='101', code='101', floor=floor)
        self.category = Category.objects.get(code='ELECTRO')
        self.list_url = reverse('ticket-list')
        self.client.force_authenticate(user=self.user)

    def _payload(self, **overrides):
        data = {
            'ticket_type_id': 2,
            'category_id': str(self.category.id),
            'room_id': str(self.room.id),
            'title': 'Не работает свет',
            'description': 'Лампы мигают вечером',
        }
        data.update(overrides)
        return data

    def _create_ticket(self, owner=None, **kwargs):
        defaults = {
            'requester': owner or self.user,
            'room': self.room,
            'category': self.category,
            'title': 'Не работает свет',
            'description': 'Лампы мигают вечером',
        }
        defaults.update(kwargs)
        return Ticket.objects.create(**defaults)

    def test_without_session_returns_401(self):
        self.client.force_authenticate(user=None)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 401)

    def test_priority_is_staff_only_and_has_a_private_history(self):
        dispatcher = User.objects.create_user(username='dispatch', email='dispatch@example.test', role=User.Role.DISPATCHER)
        worker = User.objects.create_user(username='worker', email='worker@example.test', role=User.Role.ASSIGNEE)
        ticket = self._create_ticket(assignee=worker, status=Ticket.Status.ASSIGNED)
        priority = reverse('ticket-change-priority', args=[ticket.pk])
        detail = reverse('ticket-detail', args=[ticket.pk])
        for user in (self.user, worker):
            self.client.force_authenticate(user=user)
            self.assertNotIn('SET_PRIORITY', self.client.get(detail).data['available_actions'])
            self.assertEqual(self.client.post(priority, {'priority': 'HIGH'}).status_code, 403)
        self.client.force_authenticate(user=dispatcher)
        self.assertIn('SET_PRIORITY', self.client.get(detail).data['available_actions'])
        for invalid in ({}, {'priority': 'URGENT'}):
            self.assertEqual(self.client.post(priority, invalid).status_code, 400)
        changed = self.client.post(priority, {'priority': 'HIGH'})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.data['priority'], 'HIGH')
        same = self.client.post(priority, {'priority': 'HIGH'})
        self.assertEqual(changed.data['updated_at'], same.data['updated_at'])
        entry = ticket.comments.get()
        self.assertEqual(entry.author, dispatcher)
        self.assertEqual(entry.comment_type, TicketComment.CommentType.INTERNAL)
        self.assertIn('Высокий', entry.body)
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.get(self.list_url).data['items'][0]['priority'], 'HIGH')
        self.assertEqual(self.client.get(detail).data['public_comments'], [])

    def test_priority_changes_follow_the_current_stage(self):
        actor = User.objects.create_user(username='admin-priority', email='admin-priority@example.test', role=User.Role.ADMIN)
        self.client.force_authenticate(user=actor)
        for stage in Ticket.Status:
            with self.subTest(stage=stage):
                ticket = self._create_ticket(status=stage)
                response = self.client.post(reverse('ticket-change-priority', args=[ticket.pk]), {'priority': 'LOW'})
                if stage in (Ticket.Status.CLOSED, Ticket.Status.DONE):
                    self.assertEqual(response.status_code, 409)
                    self.assertEqual(response.data['code'], 'TICKET_PRIORITY_LOCKED')
                    self.assertFalse(ticket.comments.exists())
                else:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data['priority'], 'LOW')

    def test_work_actions_and_comment_notification(self):
        from apps.notifications.models import Notification

        actor = User.objects.create_user(username='worker-feedback', email='worker-feedback@example.test', role=User.Role.ASSIGNEE)
        observer = User.objects.create_user(username='observer', email='observer@example.test', role=User.Role.AHO_HEAD)
        ticket = self._create_ticket(assignee=actor, status=Ticket.Status.IN_PROGRESS, ticket_kind=Ticket.TicketKind.EMERGENCY)
        detail = reverse('ticket-detail', args=[ticket.pk])
        url = reverse('ticket-comments', args=[ticket.pk])
        self.client.force_authenticate(user=observer)
        self.assertEqual(self.client.get(detail).data['available_actions'], [])
        self.assertEqual(self.client.post(url, {'body': 'Привет'}).status_code, 403)
        self.client.force_authenticate(user=actor)
        self.assertCountEqual(self.client.get(detail).data['available_actions'], ['COMMENT', 'INTERNAL_COMMENT', 'FINISH'])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url, {'body': 'Уточните помещение'}).status_code, 201)
        self.client.force_authenticate(user=self.user)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url, {'body': 'Первый этаж'}).status_code, 201)
        event = Notification.objects.get(ticket=ticket, event_type=Notification.EventType.PUBLIC_COMMENT)
        self.assertEqual(event.recipient, self.user)
        self.assertIn('Уточните помещение', event.body)
        self.assertEqual(self.client.get(detail).data['description'], 'Лампы мигают вечером')

    def test_only_assigned_worker_starts_and_finishes(self):
        admin = User.objects.create_user(username='admin', email='admin@test.ru', role=User.Role.ADMIN)
        worker = User.objects.create_user(username='worker', email='worker@test.ru', role=User.Role.ASSIGNEE)
        ticket = self._create_ticket(assignee=worker, status=Ticket.Status.ASSIGNED)
        detail = reverse('ticket-detail', args=[ticket.pk])
        status_url = reverse('ticket-change-status', args=[ticket.pk])
        for action, target in [('START', 'IN_PROGRESS'), ('FINISH', 'DONE')]:
            with self.subTest(action=action):
                self.client.force_authenticate(admin)
                self.assertNotIn(action, self.client.get(detail).data['available_actions'])
                payload = {'status': target, 'comment': 'Готово'}
                self.assertEqual(self.client.post(status_url, payload).status_code, 403)
                self.client.force_authenticate(worker)
                self.assertIn(action, self.client.get(detail).data['available_actions'])
                self.assertEqual(self.client.post(status_url, payload).status_code, 200)
        self.client.force_authenticate(admin)
        self.assertIn('CLOSE', self.client.get(detail).data['available_actions'])

    def test_chat_channels_and_access_after_reassignment(self):
        from django.core import mail
        from apps.notifications.models import Notification

        def actor(username, role):
            return User.objects.create_user(username=username, email=f'{username}@example.test', role=role)

        worker = actor('worker', User.Role.ASSIGNEE)
        other_worker = actor('other-worker', User.Role.ASSIGNEE)
        dispatcher = actor('dispatch', User.Role.DISPATCHER)
        admin = actor('admin', User.Role.ADMIN)
        observer = actor('observer', User.Role.AHO_HEAD)
        ticket = self._create_ticket()
        detail = reverse('ticket-detail', args=[ticket.pk])
        public = reverse('ticket-comments', args=[ticket.pk])
        internal = public + '?channel=internal'
        self.client.force_authenticate(dispatcher)
        self.assertEqual(self.client.get(internal).status_code, 403)
        ticket.assign_to(worker, dispatcher)
        ticket.change_priority(Ticket.Priority.HIGH, dispatcher)
        self.assertEqual(self.client.get(internal).data, [])
        self.assertEqual(self.client.post(public + '?channel=missing', {'body': 'Ошибка'}).status_code, 400)
        self.assertEqual(self.client.post(internal, {'body': '  '}).status_code, 400)
        self.assertEqual(self.client.post(public, {'body': 'Встречаемся у входа'}).status_code, 201)
        for sender in (dispatcher, worker, admin):
            self.client.force_authenticate(sender)
            self.assertIn('INTERNAL_COMMENT', self.client.get(detail).data['available_actions'])
            with self.captureOnCommitCallbacks(execute=True):
                saved = self.client.post(internal, {'body': 'Ключ у диспетчера'})
            self.assertEqual(saved.status_code, 201)
            self.assertEqual(saved.data['author_role'], User.Role(sender.role).name)
            self.assertEqual(len(self.client.get(public).data), 1)
            self.assertEqual(len(self.client.get(detail).data['public_comments']), 1)
        events = Notification.objects.filter(event_type=Notification.EventType.INTERNAL_COMMENT)
        self.assertCountEqual(events.values_list('recipient_id', flat=True), [worker.pk, dispatcher.pk, admin.pk, worker.pk])
        self.assertFalse(any('Ключ у диспетчера' in message.body for message in mail.outbox))
        for viewer, denied in [(self.user, 403), (observer, 403), (self.other, 404), (other_worker, 404)]:
            self.client.force_authenticate(viewer)
            self.assertEqual(self.client.get(internal).status_code, denied)
            self.assertEqual(self.client.post(internal, {'body': 'Текст'}).status_code, denied)
            self.assertFalse(events.filter(recipient=viewer).exists())
        ticket.assign_to(other_worker, dispatcher)
        self.client.force_authenticate(other_worker)
        self.assertEqual(len(self.client.get(internal).data), 3)
        self.client.force_authenticate(worker)
        self.assertEqual(self.client.get(internal).status_code, 404)
        self.assertEqual(self.client.post(internal, {'body': 'Текст'}).status_code, 404)
        self.assertFalse(any(event['event_type'] == 'INTERNAL_COMMENT' for event in self.client.get('/api/v1/notifications').data['items']))

    def test_browser_session_creates_ticket_with_csrf(self):
        browser = APIClient(enforce_csrf_checks=True)
        browser.force_login(self.user, backend='django.contrib.auth.backends.ModelBackend')
        profile = browser.get(reverse('me'))
        self.assertEqual(profile.status_code, 200)
        csrf = profile.cookies['csrftoken'].value

        rejected = browser.post(self.list_url, self._payload(), format='json')
        self.assertEqual(rejected.status_code, 403)
        self.assertFalse(Ticket.objects.filter(requester=self.user).exists())
        created = browser.post(self.list_url, self._payload(), format='json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(created.status_code, 201)
        detail = browser.get(reverse('ticket-detail', args=[created.data['id']]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['location_label'], str(self.room))
        self.assertEqual(detail.data['code'], created.data['code'])

        browser.logout()
        self.assertEqual(browser.get(self.list_url).status_code, 401)

    def test_create_returns_own_ticket(self):
        response = self.client.post(self.list_url, self._payload(), format='json')

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['title'], 'Не работает свет')
        self.assertEqual(response.data['description'], 'Лампы мигают вечером')
        self.assertEqual(response.data['current_status'], 'NEW')
        self.assertEqual(response.data['status'], 'NEW')
        self.assertEqual(response.data['ticket_type_id'], 2)
        self.assertEqual(str(response.data['requester_id']), str(self.user.id))
        self.assertEqual(str(response.data['room_id']), str(self.room.id))
        self.assertEqual(str(response.data['category_id']), str(self.category.id))
        self.assertRegex(response.data['code'], r'^T\d{5}-\d{4}$')
        self.assertEqual(response.data['priority'], 'NORMAL')
        self.assertNotIn('assignee_id', response.data)
        self.assertNotIn('ticket_kind', response.data)

    def test_ticket_code_increments_and_resets_each_year(self):
        year = timezone.localtime().year
        first = self._create_ticket()
        second = self._create_ticket(title='Вторая заявка')
        self.assertEqual(first.code, f'T00000-{year}')
        self.assertEqual(second.code, f'T00001-{year}')

        from datetime import datetime
        from unittest.mock import patch

        next_year = datetime(year + 1, 2, 1, tzinfo=timezone.get_current_timezone())
        with patch('apps.tickets.models.timezone.localtime', return_value=next_year):
            third = self._create_ticket(title='Заявка следующего года')
        self.assertEqual(third.code, f'T00000-{year + 1}')

    def test_create_rejects_unknown_ticket_type(self):
        response = self.client.post(
            self.list_url,
            self._payload(ticket_type_id=99),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_create_requires_category(self):
        payload = self._payload()
        payload.pop('category_id')
        response = self.client.post(self.list_url, payload, format='json')
        self.assertEqual(response.status_code, 400)

    def test_create_emergency_defaults_to_high_priority(self):
        response = self.client.post(
            self.list_url,
            self._payload(ticket_type_id=1),
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['ticket_type_id'], 1)
        self.assertEqual(response.data['priority'], 'HIGH')

    def test_emergency_cannot_be_postponed(self):
        worker = User.objects.create_user(
            username='worker',
            email='worker@example.ru',
            password='pass12345',
            first_name='Олег',
            last_name='Сидоров',
            role=User.Role.ASSIGNEE,
        )
        dispatcher = User.objects.create_user(
            username='dispatcher',
            email='dispatcher@example.ru',
            password='pass12345',
            first_name='Дарья',
            last_name='Диспетчерова',
            role=User.Role.DISPATCHER,
        )
        ticket = self._create_ticket(
            ticket_kind=Ticket.TicketKind.EMERGENCY,
            status=Ticket.Status.IN_PROGRESS,
            assignee=worker,
            priority=Ticket.Priority.HIGH,
        )

        with self.assertRaises(TicketConflict) as ctx:
            ticket.apply_status(Ticket.Status.POSTPONED, dispatcher)
        self.assertEqual(ctx.exception.code, 'EMERGENCY_NOT_POSTPONABLE')

    def test_create_requires_title(self):
        payload = self._payload()
        payload.pop('title')
        response = self.client.post(self.list_url, payload, format='json')
        self.assertEqual(response.status_code, 400)

    def test_failed_status_write_rolls_back_its_comment(self):
        self.user.role = User.Role.ADMIN
        self.other.role = User.Role.ASSIGNEE
        for status, operation in (
            (Ticket.Status.IN_PROGRESS, lambda t: t.apply_status(Ticket.Status.DONE, self.other, 'Готово')),
            (Ticket.Status.DONE, lambda t: t.reopen_with_comment('Проверить ещё раз', self.user)),
        ):
            with self.subTest(status=status):
                ticket = self._create_ticket(status=status, assignee=self.other)
                with patch.object(Ticket, 'save', side_effect=RuntimeError('write failed')):
                    with self.assertRaises(RuntimeError):
                        operation(ticket)
                ticket.refresh_from_db()
                self.assertEqual(ticket.status, status)
                self.assertFalse(ticket.comments.exists())

    def test_stale_ticket_cannot_reopen_after_closure(self):
        self.user.role = User.Role.ADMIN
        ticket = self._create_ticket(status=Ticket.Status.DONE, assignee=self.other)
        stale = Ticket.objects.get(pk=ticket.pk)
        ticket.apply_status(Ticket.Status.CLOSED, self.user)
        with self.assertRaises(TicketConflict):
            stale.reopen_with_comment('Проверить', self.user)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        self.assertFalse(ticket.comments.exists())

    def test_create_allows_empty_description(self):
        response = self.client.post(
            self.list_url,
            self._payload(description=''),
            format='json',
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data['title'], 'Не работает свет')
        self.assertEqual(response.data['description'], '')

    def test_create_sets_requester_priority(self):
        response = self.client.post(
            self.list_url,
            self._payload(priority='HIGH'),
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['priority'], 'HIGH')
        ticket = Ticket.objects.get(pk=response.data['id'])
        self.assertEqual(ticket.priority, Ticket.Priority.HIGH)

    def test_create_rejects_unknown_priority(self):
        response = self.client.post(
            self.list_url,
            self._payload(priority='URGENT'),
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_list_returns_only_own_active_tickets(self):
        own = self._create_ticket()
        self._create_ticket(owner=self.other)
        self._create_ticket(removed_at=timezone.now())

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(response.data['page'], 1)
        self.assertEqual(len(response.data['items']), 1)
        self.assertEqual(str(response.data['items'][0]['id']), str(own.id))

    def test_retrieve_returns_own_ticket(self):
        ticket = self._create_ticket()

        response = self.client.get(reverse('ticket-detail', args=[ticket.id]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(response.data['id']), str(ticket.id))

    def test_retrieve_foreign_ticket_returns_404(self):
        ticket = self._create_ticket(owner=self.other)

        response = self.client.get(reverse('ticket-detail', args=[ticket.id]))

        self.assertEqual(response.status_code, 404)

    def test_update_methods_are_not_allowed(self):
        ticket = self._create_ticket()
        url = reverse('ticket-detail', args=[ticket.id])

        patched = self.client.patch(
            url,
            {'description': 'Свет мигает'},
            format='json',
        )
        replaced = self.client.put(
            url,
            {'description': 'Заменить лампу'},
            format='json',
        )

        self.assertEqual(patched.status_code, 405)
        self.assertEqual(replaced.status_code, 405)
        ticket.refresh_from_db()
        self.assertEqual(ticket.description, 'Лампы мигают вечером')

    def test_status_filter_accepts_openapi_code(self):
        assigned = self._create_ticket(status=Ticket.Status.ASSIGNED)
        self._create_ticket()

        response = self.client.get(self.list_url, {'status': 'ASSIGNED'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(str(response.data['items'][0]['id']), str(assigned.id))
        self.assertEqual(response.data['items'][0]['status'], 'ASSIGNED')

    def test_delete_hides_new_ticket(self):
        ticket = self._create_ticket()

        response = self.client.delete(reverse('ticket-detail', args=[ticket.id]))

        self.assertEqual(response.status_code, 204)
        ticket.refresh_from_db()
        self.assertIsNotNone(ticket.removed_at)
        self.assertEqual(
            self.client.get(reverse('ticket-detail', args=[ticket.id])).status_code,
            404,
        )

    def test_delete_not_new_returns_409(self):
        ticket = self._create_ticket(status=Ticket.Status.IN_PROGRESS)

        response = self.client.delete(reverse('ticket-detail', args=[ticket.id]))

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'TICKET_NOT_NEW')
        ticket.refresh_from_db()
        self.assertIsNone(ticket.removed_at)

    def test_add_and_list_public_comments(self):
        ticket = self._create_ticket()
        url = reverse('ticket-comments', args=[ticket.id])
        original_description = ticket.description

        created = self.client.post(
            url,
            {'body': 'Проблема чаще после 14:00'},
            format='json',
        )

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data['body'], 'Проблема чаще после 14:00')
        self.assertEqual(str(created.data['ticket_id']), str(ticket.id))
        self.assertEqual(str(created.data['author_user_id']), str(self.user.id))

        TicketComment.objects.create(
            ticket=ticket,
            author=self.user,
            comment_type=TicketComment.CommentType.INTERNAL,
            body='Служебная заметка',
        )
        TicketComment.objects.create(
            ticket=ticket,
            author=self.user,
            body='Удаленный',
            deleted_at=timezone.now(),
        )

        listed = self.client.get(url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        self.assertEqual(listed.data[0]['body'], 'Проблема чаще после 14:00')

        detail = self.client.get(reverse('ticket-detail', args=[ticket.id]))
        self.assertEqual(len(detail.data['public_comments']), 1)
        ticket.refresh_from_db()
        self.assertEqual(ticket.description, original_description)

    def test_comments_on_foreign_ticket_return_404(self):
        ticket = self._create_ticket(owner=self.other)
        url = reverse('ticket-comments', args=[ticket.id])

        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.post(url, {'body': 'Чужой'}, format='json').status_code,
            404,
        )

