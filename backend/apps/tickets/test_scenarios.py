from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Room
from apps.notifications.models import Notification
from apps.catalog.models import Category
from apps.tickets.models import Ticket


class DefenseScenarioTests(APITestCase):
    """Сценарии защиты: роли, ЖЦ заявки, уведомления, отказы в доступе."""

    def setUp(self):
        self.requester = User.objects.create_user(
            username='peer',
            email='peer@example.ru',
            password='pass12345',
            first_name='Иван',
            last_name='Иванов',
            role=User.Role.REQUESTER,
        )
        self.other_requester = User.objects.create_user(
            username='peer2',
            email='peer2@example.ru',
            password='pass12345',
            first_name='Пётр',
            last_name='Петров',
            role=User.Role.REQUESTER,
        )
        self.worker = User.objects.create_user(
            username='worker',
            email='worker@example.ru',
            password='pass12345',
            first_name='Олег',
            last_name='Сидоров',
            role=User.Role.ASSIGNEE,
        )
        self.other_worker = User.objects.create_user(
            username='worker2',
            email='worker2@example.ru',
            password='pass12345',
            first_name='Никита',
            last_name='Кузнецов',
            role=User.Role.ASSIGNEE,
        )
        self.dispatcher = User.objects.create_user(
            username='dispatcher',
            email='dispatcher@example.ru',
            password='pass12345',
            first_name='Дарья',
            last_name='Диспетчерова',
            role=User.Role.DISPATCHER,
        )
        self.admin = User.objects.create_user(
            username='desk-admin',
            email='desk-admin@example.ru',
            password='pass12345',
            first_name='Админ',
            last_name='Helpdesk',
            role=User.Role.ADMIN,
        )
        building = Building.objects.create(name='Тестовый корпус', code='TEST-S')
        floor = Floor.objects.create(name='1', code='1', building=building)
        self.room = Room.objects.create(name='101', code='101', floor=floor)
        self.category = Category.objects.get(code='ELECTRO')
        self.list_url = reverse('ticket-list')

    def _auth(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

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

    def _create_via_api(self, user=None):
        client = self._auth(user or self.requester)
        with self.captureOnCommitCallbacks(execute=True):
            response = client.post(self.list_url, self._payload(), format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def _detail(self, ticket_id):
        return reverse('ticket-detail', args=[ticket_id])

    def test_unauthenticated_requests_return_401(self):
        urls = [
            self.list_url,
            reverse('me'),
            reverse('notification-list'),
            reverse('user-list'),
            reverse('assignee-list'),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 401, url)

    def test_requester_creates_and_views_own_ticket(self):
        created = self._create_via_api()
        self.assertEqual(created['current_status'], 'NEW')
        self.assertRegex(created['code'], r'^T\d{5}-\d{4}$')
        self.assertNotIn('assignee_id', created)

        client = self._auth(self.requester)
        detail = client.get(self._detail(created['id']))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['title'], 'Не работает свет')
        self.assertEqual(detail.data['description'], 'Лампы мигают вечером')
        self.assertNotIn('assignee_id', detail.data)

        listed = client.get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data['total'], 1)
        self.assertEqual(listed.data['items'][0]['id'], created['id'])

    def test_dispatcher_is_notified_to_assign_new_ticket(self):
        created = self._create_via_api()
        notes = Notification.objects.filter(
            recipient=self.dispatcher,
            ticket_id=created['id'],
            event_type=Notification.EventType.TICKET_NEEDS_ASSIGNMENT,
        )
        self.assertEqual(notes.count(), 1)

        client = self._auth(self.dispatcher)
        response = client.get(reverse('notification-list'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['total'], 1)
        self.assertEqual(
            response.data['items'][0]['event_type'],
            'TICKET_NEEDS_ASSIGNMENT',
        )
        self.assertEqual(
            str(response.data['items'][0]['ticket_id']),
            str(created['id']),
        )

        requester_notes = self._auth(self.requester).get(
            reverse('notification-list'),
        )
        self.assertEqual(requester_notes.data['total'], 0)

    def test_dispatcher_assigns_executor(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)

        assignees = dispatcher.get(reverse('assignee-list'))
        self.assertEqual(assignees.status_code, 200)
        ids = {str(item['id']) for item in assignees.data}
        self.assertIn(str(self.worker.id), ids)
        self.assertNotIn(str(self.requester.id), ids)

        with self.captureOnCommitCallbacks(execute=True):
            assigned = dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        self.assertEqual(assigned.status_code, 200, assigned.data)
        self.assertEqual(assigned.data['status'], 'ASSIGNED')
        self.assertEqual(assigned.data['assignee_id'], str(self.worker.id))
        self.assertEqual(
            assigned.data['requester']['email'],
            self.requester.email,
        )

        requester = self._auth(self.requester).get(self._detail(created['id']))
        self.assertEqual(requester.status_code, 200)
        self.assertEqual(requester.data['status'], 'ASSIGNED')
        self.assertNotIn('assignee_id', requester.data)

        worker_notes = Notification.objects.filter(
            recipient=self.worker,
            event_type=Notification.EventType.TICKET_ASSIGNED,
        )
        requester_notes = Notification.objects.filter(
            recipient=self.requester,
            event_type=Notification.EventType.TICKET_ASSIGNED,
        )
        self.assertEqual(worker_notes.count(), 1)
        self.assertEqual(requester_notes.count(), 1)

    def test_assignee_works_comments_and_changes_status(self):
        created = self._create_via_api()
        with self.captureOnCommitCallbacks(execute=True):
            self._auth(self.dispatcher).post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )

        worker = self._auth(self.worker)
        listed = worker.get(self.list_url)
        self.assertEqual(listed.data['total'], 1)
        self.assertEqual(listed.data['items'][0]['id'], created['id'])

        comment = worker.post(
            f'{self._detail(created["id"])}/comments',
            {'body': 'Проверил щиток, меняю лампу'},
            format='json',
        )
        self.assertEqual(comment.status_code, 201, comment.data)

        with self.captureOnCommitCallbacks(execute=True):
            in_progress = worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
        self.assertEqual(in_progress.status_code, 200, in_progress.data)
        self.assertEqual(in_progress.data['status'], 'IN_PROGRESS')

        with self.captureOnCommitCallbacks(execute=True):
            done = worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(done.data['status'], 'DONE')
        comment_bodies = [item['body'] for item in done.data['public_comments']]
        self.assertIn('Проверил щиток, меняю лампу', comment_bodies)
        self.assertIn('Лампы заменены', comment_bodies)

        requester_status_notes = Notification.objects.filter(
            recipient=self.requester,
            event_type=Notification.EventType.TICKET_STATUS_CHANGED,
        )
        self.assertGreaterEqual(requester_status_notes.count(), 2)
        done_note = requester_status_notes.filter(body__contains='выполнена').latest(
            'created_at',
        )
        self.assertIn(created['code'], done_note.body)
        self.assertIn(created['title'], done_note.body)
        self.assertIn('Лампы заменены', done_note.body)
        self.assertIn('Комментарий исполнителя:', done_note.body)
        self.assertNotIn('DONE', done_note.body)
        self.assertNotIn(created['id'], done_note.body)

        in_progress_note = requester_status_notes.filter(
            body__contains='принята в работу',
        ).first()
        self.assertIsNotNone(in_progress_note)
        self.assertNotIn('IN_PROGRESS', in_progress_note.body)

    def test_dispatcher_reopens_done_ticket_with_comment(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )

        with self.captureOnCommitCallbacks(execute=True):
            reopened = dispatcher.post(
                f'{self._detail(created["id"])}/reopen',
                {'comment': 'Свет снова мигает, вернуть тому же исполнителю'},
                format='json',
            )
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertEqual(reopened.data['status'], 'IN_PROGRESS')
        self.assertEqual(reopened.data['assignee_id'], str(self.worker.id))
        comments = [item['body'] for item in reopened.data['public_comments']]
        self.assertIn(
            'Свет снова мигает, вернуть тому же исполнителю',
            comments,
        )

        returned = Notification.objects.filter(
            recipient=self.worker,
            event_type=Notification.EventType.TICKET_RETURNED,
        )
        self.assertEqual(returned.count(), 1)
        self.assertIn('переоткрыта', returned.get().body)
        self.assertIn('Комментарий диспетчера:', returned.get().body)
        self.assertIn('Свет снова мигает', returned.get().body)

        requester_reopen = Notification.objects.filter(
            recipient=self.requester,
            event_type=Notification.EventType.TICKET_STATUS_CHANGED,
            body__contains='переоткрыта',
        )
        self.assertEqual(requester_reopen.count(), 1)
        self.assertIn('Комментарий диспетчера:', requester_reopen.get().body)

        missing_comment = dispatcher.post(
            f'{self._detail(created["id"])}/reopen',
            {},
            format='json',
        )
        self.assertEqual(missing_comment.status_code, 400)

        already_open = dispatcher.post(
            f'{self._detail(created["id"])}/reopen',
            {'comment': 'ещё раз'},
            format='json',
        )
        self.assertEqual(already_open.status_code, 409)
        self.assertEqual(already_open.data['code'], 'TICKET_NOT_REOPENABLE')

    def test_dispatcher_closes_done_ticket(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )

        with self.captureOnCommitCallbacks(execute=True):
            closed = dispatcher.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'CLOSED'},
                format='json',
            )
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data['status'], 'CLOSED')
        self.assertIsNotNone(closed.data['closed_at'])

    def test_full_defense_lifecycle(self):
        created = self._create_via_api()
        ticket_url = self._detail(created['id'])
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            assigned = dispatcher.post(
                f'{ticket_url}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        self.assertEqual(assigned.data['status'], 'ASSIGNED')

        worker = self._auth(self.worker)
        worker.post(
            f'{ticket_url}/comments',
            {'body': 'Приступил'},
            format='json',
        )
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(
                worker.post(
                    f'{ticket_url}/status',
                    {'status': 'IN_PROGRESS'},
                    format='json',
                ).data['status'],
                'IN_PROGRESS',
            )
            self.assertEqual(
                worker.post(
                    f'{ticket_url}/status',
                    {'status': 'DONE', 'comment': 'Лампы заменены'},
                    format='json',
                ).data['status'],
                'DONE',
            )
            reopened = dispatcher.post(
                f'{ticket_url}/reopen',
                {'comment': 'Проверить повторно'},
                format='json',
            )
        self.assertEqual(reopened.data['status'], 'IN_PROGRESS')
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{ticket_url}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
            closed = dispatcher.post(
                f'{ticket_url}/status',
                {'status': 'CLOSED'},
                format='json',
            )
        self.assertEqual(closed.data['status'], 'CLOSED')

    def test_admin_manages_user_role(self):
        admin = self._auth(self.admin)
        listed = admin.get(reverse('user-list'))
        self.assertEqual(listed.status_code, 200)
        emails = {item['email'] for item in listed.data}
        self.assertIn(self.requester.email, emails)

        patched = admin.patch(
            reverse('user-role', args=[self.other_requester.id]),
            {'role': 'DISPATCHER'},
            format='json',
        )
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.data['roles'], ['DISPATCHER'])
        self.other_requester.refresh_from_db()
        self.assertEqual(self.other_requester.role, User.Role.DISPATCHER)

        me = self._auth(self.other_requester).get(reverse('me'))
        self.assertEqual(me.data['roles'], ['DISPATCHER'])

    def test_requester_cannot_assign_or_manage_users(self):
        created = self._create_via_api()
        requester = self._auth(self.requester)
        assign = requester.post(
            f'{self._detail(created["id"])}/assign',
            {'assignee_id': str(self.worker.id)},
            format='json',
        )
        self.assertEqual(assign.status_code, 403)

        users = requester.get(reverse('user-list'))
        self.assertEqual(users.status_code, 403)

        role = requester.patch(
            reverse('user-role', args=[self.worker.id]),
            {'role': 'ADMIN'},
            format='json',
        )
        self.assertEqual(role.status_code, 403)

        assignees = requester.get(reverse('assignee-list'))
        self.assertEqual(assignees.status_code, 403)

    def test_assignee_cannot_see_unassigned_or_foreign_ticket(self):
        created = self._create_via_api()
        worker = self._auth(self.worker)
        self.assertEqual(worker.get(self._detail(created['id'])).status_code, 404)
        self.assertEqual(worker.get(self.list_url).data['total'], 0)

        with self.captureOnCommitCallbacks(execute=True):
            self._auth(self.dispatcher).post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.other_worker.id)},
                format='json',
            )
        self.assertEqual(
            self._auth(self.worker).get(self._detail(created['id'])).status_code,
            404,
        )

    def test_other_requester_gets_404_on_foreign_ticket(self):
        created = self._create_via_api()
        other = self._auth(self.other_requester)
        self.assertEqual(other.get(self._detail(created['id'])).status_code, 404)
        self.assertEqual(
            other.post(
                f'{self._detail(created["id"])}/comments',
                {'body': 'Чужой'},
                format='json',
            ).status_code,
            404,
        )

    def test_dispatcher_cannot_take_work_instead_of_assignee(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        taken = dispatcher.post(
            f'{self._detail(created["id"])}/status',
            {'status': 'IN_PROGRESS'},
            format='json',
        )
        self.assertEqual(taken.status_code, 403)

    def test_done_without_comment_is_400(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
        response = worker.post(
            f'{self._detail(created["id"])}/status',
            {'status': 'DONE'},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('comment', response.data)

    def test_reopen_without_comment_is_400(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
        response = dispatcher.post(
            f'{self._detail(created["id"])}/reopen',
            {'comment': ''},
            format='json',
        )
        self.assertEqual(response.status_code, 400)

    def test_status_shortcut_cannot_replace_reopen(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
        skipped = dispatcher.post(
            f'{self._detail(created["id"])}/status',
            {'status': 'IN_PROGRESS'},
            format='json',
        )
        self.assertEqual(skipped.status_code, 409)
        self.assertEqual(skipped.data['code'], 'REOPEN_REQUIRED')

    def test_cannot_edit_or_assign_after_work_started(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )

        patched = self._auth(self.requester).patch(
            self._detail(created['id']),
            {'description': 'уже нельзя'},
            format='json',
        )
        self.assertEqual(patched.status_code, 405)

        deleted = self._auth(self.requester).delete(self._detail(created['id']))
        self.assertEqual(deleted.status_code, 409)
        self.assertEqual(deleted.data['code'], 'TICKET_NOT_NEW')

        assigned = dispatcher.post(
            f'{self._detail(created["id"])}/assign',
            {'assignee_id': str(self.other_worker.id)},
            format='json',
        )
        self.assertEqual(assigned.status_code, 409)
        self.assertEqual(assigned.data['code'], 'TICKET_NOT_ASSIGNABLE')

    def test_dispatcher_cannot_edit_requester_ticket(self):
        created = self._create_via_api()
        patched = self._auth(self.dispatcher).patch(
            self._detail(created['id']),
            {'description': 'правка диспетчера'},
            format='json',
        )
        self.assertEqual(patched.status_code, 405)

    def test_unknown_ticket_returns_404(self):
        missing = '00000000-0000-0000-0000-000000000001'
        response = self._auth(self.requester).get(self._detail(missing))
        self.assertEqual(response.status_code, 404)

    def test_assignee_cannot_reopen(self):
        created = self._create_via_api()
        dispatcher = self._auth(self.dispatcher)
        with self.captureOnCommitCallbacks(execute=True):
            dispatcher.post(
                f'{self._detail(created["id"])}/assign',
                {'assignee_id': str(self.worker.id)},
                format='json',
            )
        worker = self._auth(self.worker)
        with self.captureOnCommitCallbacks(execute=True):
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            worker.post(
                f'{self._detail(created["id"])}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
        reopened = worker.post(
            f'{self._detail(created["id"])}/reopen',
            {'comment': 'сам себе'},
            format='json',
        )
        self.assertEqual(reopened.status_code, 403)

    def test_aho_head_sees_all_tickets_but_cannot_assign(self):
        created = self._create_via_api()
        aho = User.objects.create_user(
            username='aho',
            email='aho@example.ru',
            password='pass12345',
            first_name='Анна',
            last_name='Хозяйства',
            role=User.Role.AHO_HEAD,
        )
        listed = self._auth(aho).get(self.list_url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data['total'], 1)
        self.assertEqual(listed.data['items'][0]['id'], created['id'])
        assigned = self._auth(aho).post(
            f'{self._detail(created["id"])}/assign',
            {'assignee_id': str(self.worker.id)},
            format='json',
        )
        self.assertEqual(assigned.status_code, 403)
