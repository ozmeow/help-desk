from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connections
from django.test import TransactionTestCase, skipUnlessDBFeature

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Room
from apps.tickets.exceptions import TicketConflict
from apps.tickets.models import Ticket


class TicketConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_only_one_concurrent_completion_publishes_a_comment(self):
        admin = User.objects.create_user(username='admin', email='admin@example.test', role=User.Role.ADMIN)
        worker = User.objects.create_user(username='worker', email='worker@example.test', role=User.Role.ASSIGNEE)
        floor = Floor.objects.create(
            name='1', code='1', building=Building.objects.create(name='Тест', code='TEST-LOCK'),
        )
        ticket = Ticket.objects.create(
            title='Свет', requester=admin, assignee=worker, status=Ticket.Status.IN_PROGRESS,
            room=Room.objects.create(name='101', code='101', floor=floor),
        )
        ready = Barrier(2, timeout=10)

        def finish(comment):
            try:
                current = Ticket.objects.get(pk=ticket.pk)
                ready.wait()
                current.apply_status(Ticket.Status.DONE, worker, comment)
                return 'DONE'
            except TicketConflict as exc:
                return exc.code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(finish, ('Первая смена', 'Вторая смена')))
        self.assertCountEqual(results, ['DONE', 'TICKET_STATUS_UNCHANGED'])
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.DONE)
        self.assertEqual(ticket.comments.count(), 1)
