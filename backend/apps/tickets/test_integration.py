from django.core.cache import cache
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.locations.models import Building, Room
from apps.notifications.models import Notification
from apps.tickets.models import Ticket


class UserContourIntegrationTests(APITestCase):
    """Сквозные сценарии: Keycloak JWT + пользовательский API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cache.clear()
        cls.peer_tokens = cls._fetch_tokens('peer', 'password')
        cls.admin_tokens = cls._fetch_tokens('desk-admin', 'password')
        cls.dispatcher_tokens = cls._fetch_tokens('dispatcher', 'password')
        cls.worker_tokens = cls._fetch_tokens('worker', 'password')
        cls.keycloak_ready = (
            cls.peer_tokens.status_code == 200
            and cls.admin_tokens.status_code == 200
            and cls.peer_tokens.data.get('access_token')
        )
        cls.backoffice_ready = (
            cls.dispatcher_tokens.status_code == 200
            and cls.worker_tokens.status_code == 200
            and cls.dispatcher_tokens.data.get('access_token')
            and cls.worker_tokens.data.get('access_token')
        )
        cls.skip_reason = (
            'Keycloak недоступен: '
            f'peer={cls.peer_tokens.status_code} admin={cls.admin_tokens.status_code}'
        )

    @staticmethod
    def _fetch_tokens(username, password):
        client = APIClient()
        return client.post(
            '/api/v1/token/',
            {'username': username, 'password': password},
            format='json',
        )

    def setUp(self):
        super().setUp()
        if not self.keycloak_ready:
            self.skipTest(self.skip_reason)
        cache.clear()

    def _client(self, tokens):
        client = APIClient()
        client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {tokens.data["access_token"]}',
        )
        return client

    def _catalog(self, client):
        types = client.get('/api/v1/reference/ticket-types')
        categories = client.get('/api/v1/reference/categories')
        buildings = client.get('/api/v1/reference/buildings')
        self.assertEqual(types.status_code, 200, types.data)
        self.assertEqual(categories.status_code, 200, categories.data)
        self.assertEqual(buildings.status_code, 200, buildings.data)
        building = next(item for item in buildings.data if item['code'] == 'A')
        floors = client.get(f'/api/v1/reference/buildings/{building["id"]}/floors')
        self.assertEqual(floors.status_code, 200, floors.data)
        rooms = client.get(
            f'/api/v1/reference/floors/{floors.data[0]["id"]}/rooms',
        )
        self.assertEqual(rooms.status_code, 200, rooms.data)
        category = next(item for item in categories.data if item['code'] == 'ELECTRO')
        return {
            'ticket_type_id': 2,
            'category_id': category['id'],
            'room_id': rooms.data[0]['id'],
            'title': 'Не работает свет',
            'description': 'Интеграционный тест: лампы мигают вечером',
        }

    def test_wrong_password_is_rejected(self):
        response = self.client.post(
            '/api/v1/token/',
            {'username': 'peer', 'password': 'wrong'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_peer_receives_jwt_and_profile(self):
        from apps.accounts.jwt import decode_access_token, token_audiences

        payload = decode_access_token(self.peer_tokens.data['access_token'])
        self.assertEqual(payload.get('azp'), 'helpdesk')
        self.assertIn('email', payload)
        aud = payload.get('aud')
        if aud is not None:
            values = {aud} if isinstance(aud, str) else set(aud)
            self.assertTrue(token_audiences() & values, payload)

        me = self._client(self.peer_tokens).get('/api/v1/me')
        self.assertEqual(me.status_code, 200, me.data)
        self.assertEqual(me.data['email'], 'peer@example.ru')
        self.assertEqual(me.data['roles'], ['REQUESTER'])
        self.assertIn('requester_kind', me.data)
        self.assertIn('middle_name', me.data)

    def test_desk_admin_profile_has_admin_role(self):
        me = self._client(self.admin_tokens).get('/api/v1/me')
        self.assertEqual(me.status_code, 200, me.data)
        self.assertEqual(me.data['email'], 'desk-admin@example.ru')
        self.assertEqual(me.data['roles'], ['ADMIN'])

    def test_refresh_token_issues_new_access_token(self):
        refresh = self.peer_tokens.data.get('refresh_token')
        self.assertTrue(refresh)
        response = self.client.post(
            '/api/v1/token/',
            {'refresh_token': refresh},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data.get('access_token'))
        me = APIClient()
        me.credentials(
            HTTP_AUTHORIZATION=f'Bearer {response.data["access_token"]}',
        )
        profile = me.get('/api/v1/me')
        self.assertEqual(profile.status_code, 200, profile.data)
        self.assertEqual(profile.data['email'], 'peer@example.ru')

    def test_me_without_token_is_401(self):
        response = self.client.get('/api/v1/me')
        self.assertEqual(response.status_code, 401)

    def test_reference_catalog_is_available(self):
        client = self._client(self.peer_tokens)
        payload = self._catalog(client)
        types = client.get('/api/v1/reference/ticket-types')
        self.assertEqual(
            [item['code'] for item in types.data],
            ['EMERGENCY', 'SERVICE'],
        )
        self.assertTrue(payload['category_id'])
        self.assertTrue(payload['room_id'])

    def test_create_ticket_from_reference_ids(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data['current_status'], 'NEW')
        self.assertEqual(created.data['ticket_type_id'], 2)
        self.assertEqual(created.data['title'], 'Не работает свет')
        self.assertRegex(created.data['code'], r'^T\d{5}-\d{4}$')
        self.assertNotIn('assignee_id', created.data)
        detail = client.get(f'/api/v1/tickets/{created.data["id"]}')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data['title'], created.data['title'])
        self.assertEqual(detail.data['description'], created.data['description'])
        self.assertEqual(detail.data['public_comments'], [])

    def test_create_rejects_invalid_type_and_inactive_room(self):
        client = self._client(self.peer_tokens)
        payload = self._catalog(client)
        unknown_type = client.post(
            '/api/v1/tickets',
            {**payload, 'ticket_type_id': 99},
            format='json',
        )
        self.assertEqual(unknown_type.status_code, 400)

        building = Building.objects.get(code='A')
        floor = building.floors.get(code='1')
        hidden = Room.objects.create(
            name='скрытая',
            code='HIDDEN-IT',
            floor=floor,
            is_active=False,
        )
        inactive_room = client.post(
            '/api/v1/tickets',
            {**payload, 'room_id': str(hidden.id)},
            format='json',
        )
        self.assertEqual(inactive_room.status_code, 400)

    def test_create_requires_title(self):
        client = self._client(self.peer_tokens)
        payload = self._catalog(client)
        payload.pop('title')
        response = client.post('/api/v1/tickets', payload, format='json')
        self.assertEqual(response.status_code, 400)

    def test_list_and_status_filter(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        listed = client.get('/api/v1/tickets')
        self.assertEqual(listed.status_code, 200)
        self.assertGreaterEqual(listed.data['total'], 1)
        ids = {item['id'] for item in listed.data['items']}
        self.assertIn(created.data['id'], ids)

        filtered = client.get('/api/v1/tickets', {'status': 'NEW'})
        self.assertEqual(filtered.status_code, 200)
        self.assertTrue(all(item['status'] == 'NEW' for item in filtered.data['items']))

        invalid = client.get('/api/v1/tickets', {'status': 'NOPE'})
        self.assertEqual(invalid.status_code, 400)

    def test_foreign_ticket_is_hidden_from_another_requester(self):
        peer = self._client(self.peer_tokens)
        created = peer.post('/api/v1/tickets', self._catalog(peer), format='json')
        self.assertEqual(created.status_code, 201, created.data)

        other = User.objects.create_user(
            username='other-peer',
            email='other-peer@example.ru',
            first_name='Пётр',
            last_name='Петров',
            role=User.Role.REQUESTER,
        )
        stranger = APIClient()
        stranger.force_authenticate(user=other)
        hidden = stranger.get(f'/api/v1/tickets/{created.data["id"]}')
        self.assertEqual(hidden.status_code, 404)
        comments = stranger.post(
            f'/api/v1/tickets/{created.data["id"]}/comments',
            {'body': 'Чужой комментарий'},
            format='json',
        )
        self.assertEqual(comments.status_code, 404)

    def test_admin_can_view_requester_ticket(self):
        peer = self._client(self.peer_tokens)
        created = peer.post('/api/v1/tickets', self._catalog(peer), format='json')
        self.assertEqual(created.status_code, 201, created.data)

        admin = self._client(self.admin_tokens)
        detail = admin.get(f'/api/v1/tickets/{created.data["id"]}')
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data['requester']['email'], 'peer@example.ru')
        self.assertIn('assignee_id', detail.data)

    def test_public_comment_flow(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        url = f'/api/v1/tickets/{created.data["id"]}/comments'
        posted = client.post(url, {'body': 'Свет мигает вечером'}, format='json')
        self.assertEqual(posted.status_code, 201, posted.data)
        listed = client.get(url)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        detail = client.get(f'/api/v1/tickets/{created.data["id"]}')
        self.assertEqual(len(detail.data['public_comments']), 1)
        self.assertEqual(detail.data['description'], created.data['description'])

    def test_delete_new_ticket(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        ticket_id = created.data['id']

        deleted = client.delete(f'/api/v1/tickets/{ticket_id}')
        self.assertEqual(deleted.status_code, 204)
        missing = client.get(f'/api/v1/tickets/{ticket_id}')
        self.assertEqual(missing.status_code, 404)

    def test_cannot_edit_or_delete_after_assignment(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        ticket = Ticket.objects.get(pk=created.data['id'])
        assignee = User.objects.create_user(
            username='worker-it',
            email='worker-it@example.ru',
            first_name='Олег',
            last_name='Сидоров',
            role=User.Role.ASSIGNEE,
        )
        ticket.assignee = assignee
        ticket.status = Ticket.Status.ASSIGNED
        with self.captureOnCommitCallbacks(execute=True):
            ticket.save()

        patched = client.patch(
            f'/api/v1/tickets/{ticket.id}',
            {'description': 'уже нельзя'},
            format='json',
        )
        self.assertEqual(patched.status_code, 405)

        deleted = client.delete(f'/api/v1/tickets/{ticket.id}')
        self.assertEqual(deleted.status_code, 409)
        self.assertEqual(deleted.data['code'], 'TICKET_NOT_NEW')

        listed = client.get('/api/v1/tickets', {'status': 'ASSIGNED'})
        self.assertEqual(listed.status_code, 200)
        self.assertIn(str(ticket.id), {item['id'] for item in listed.data['items']})

    def test_assignment_notifies_requester_and_hides_assignee(self):
        client = self._client(self.peer_tokens)
        created = client.post('/api/v1/tickets', self._catalog(client), format='json')
        empty = client.get('/api/v1/notifications')
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.data['total'], 0)

        ticket = Ticket.objects.get(pk=created.data['id'])
        assignee = User.objects.create_user(
            username='assignee-it',
            email='assignee-it@example.ru',
            first_name='Олег',
            last_name='Сидоров',
            role=User.Role.ASSIGNEE,
        )
        ticket.assignee = assignee
        ticket.status = Ticket.Status.ASSIGNED
        with self.captureOnCommitCallbacks(execute=True):
            ticket.save()

        notes = client.get('/api/v1/notifications')
        self.assertEqual(notes.status_code, 200, notes.data)
        self.assertEqual(notes.data['total'], 1)
        item = notes.data['items'][0]
        self.assertEqual(item['event_type'], 'TICKET_ASSIGNED')
        self.assertEqual(str(item['ticket_id']), str(created.data['id']))
        self.assertNotIn('Сидоров', item['body'])
        self.assertNotIn(assignee.email, item['body'])
        self.assertEqual(
            Notification.objects.filter(ticket=ticket).count(),
            2,
        )
        detail = client.get(f'/api/v1/tickets/{ticket.id}')
        self.assertNotIn('assignee_id', detail.data)

    def test_defense_lifecycle_with_dispatcher_and_worker(self):
        if not self.backoffice_ready:
            self.skipTest(
                'В Keycloak нет dispatcher/worker. '
                'Пересоздайте контейнер: docker compose up -d --force-recreate keycloak',
            )
        dispatcher = self._client(self.dispatcher_tokens)
        worker = self._client(self.worker_tokens)
        peer = self._client(self.peer_tokens)

        self.assertEqual(dispatcher.get('/api/v1/me').data['roles'], ['DISPATCHER'])
        self.assertEqual(worker.get('/api/v1/me').data['roles'], ['ASSIGNEE'])

        with self.captureOnCommitCallbacks(execute=True):
            created = peer.post(
                '/api/v1/tickets',
                self._catalog(peer),
                format='json',
            )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data['title'], 'Не работает свет')
        ticket_id = str(created.data['id'])

        needs_assign = dispatcher.get('/api/v1/notifications')
        self.assertEqual(needs_assign.status_code, 200)
        self.assertTrue(
            any(
                item['event_type'] == 'TICKET_NEEDS_ASSIGNMENT'
                and str(item['ticket_id']) == ticket_id
                for item in needs_assign.data['items']
            ),
            needs_assign.data,
        )

        worker_id = str(worker.get('/api/v1/me').data['id'])
        assignees = dispatcher.get('/api/v1/reference/assignees')
        self.assertEqual(assignees.status_code, 200, assignees.data)
        self.assertIn(worker_id, {str(item['id']) for item in assignees.data})

        with self.captureOnCommitCallbacks(execute=True):
            assigned = dispatcher.post(
                f'/api/v1/tickets/{ticket_id}/assign',
                {'assignee_id': worker_id},
                format='json',
            )
        self.assertEqual(assigned.status_code, 200, assigned.data)
        self.assertEqual(assigned.data['status'], 'ASSIGNED')
        self.assertEqual(assigned.data['assignee_id'], worker_id)

        listed = worker.get('/api/v1/tickets')
        self.assertIn(ticket_id, {str(item['id']) for item in listed.data['items']})

        comment = worker.post(
            f'/api/v1/tickets/{ticket_id}/comments',
            {'body': 'Приступил к работе'},
            format='json',
        )
        self.assertEqual(comment.status_code, 201, comment.data)

        with self.captureOnCommitCallbacks(execute=True):
            in_progress = worker.post(
                f'/api/v1/tickets/{ticket_id}/status',
                {'status': 'IN_PROGRESS'},
                format='json',
            )
            done = worker.post(
                f'/api/v1/tickets/{ticket_id}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
            reopened = dispatcher.post(
                f'/api/v1/tickets/{ticket_id}/reopen',
                {'comment': 'Проверить повторно'},
                format='json',
            )
            done_again = worker.post(
                f'/api/v1/tickets/{ticket_id}/status',
                {'status': 'DONE', 'comment': 'Лампы заменены'},
                format='json',
            )
            closed = dispatcher.post(
                f'/api/v1/tickets/{ticket_id}/status',
                {'status': 'CLOSED'},
                format='json',
            )
        self.assertEqual(in_progress.data['status'], 'IN_PROGRESS')
        self.assertEqual(done.data['status'], 'DONE')
        self.assertEqual(reopened.status_code, 200, reopened.data)
        self.assertEqual(reopened.data['status'], 'IN_PROGRESS')
        self.assertEqual(done_again.data['status'], 'DONE')
        self.assertEqual(closed.data['status'], 'CLOSED')

        forbidden = peer.post(
            f'/api/v1/tickets/{ticket_id}/assign',
            {'assignee_id': worker_id},
            format='json',
        )
        self.assertEqual(forbidden.status_code, 403)

        users = self._client(self.admin_tokens).get('/api/v1/users')
        self.assertEqual(users.status_code, 200, users.data)
        self.assertTrue(any(item['email'] == 'peer@example.ru' for item in users.data))
