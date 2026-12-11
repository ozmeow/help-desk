from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.catalog.models import Category
from apps.locations.models import Room
from apps.tickets.models import Ticket


class TicketAdminWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(
            username='administrator', email='admin@example.test', role=User.Role.ADMIN,
        )
        cls.worker = User.objects.create_user(
            username='worker', email='worker@example.test', role=User.Role.ASSIGNEE,
        )
        cls.ticket = Ticket.objects.create(
            title='Свет', requester=cls.admin, room=Room.objects.first(),
            category=Category.objects.get(code='ELECTRO'),
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse('admin:tickets_ticket_change', args=[self.ticket.pk])

    def edit(self, **fields):
        comments = list(self.ticket.comments.all())
        data = {
            'requester': str(self.admin.pk), 'room': str(self.ticket.room_id),
            'category': str(self.ticket.category_id), 'title': self.ticket.title,
            'ticket_kind': self.ticket.ticket_kind, 'priority': self.ticket.priority,
            'comments-TOTAL_FORMS': len(comments), 'comments-INITIAL_FORMS': len(comments),
            '_save': 'Сохранить',
        }
        for index, comment in enumerate(comments):
            prefix = f'comments-{index}-'
            data.update({
                prefix + 'id': str(comment.pk), prefix + 'author': str(comment.author_id),
                prefix + 'comment_type': comment.comment_type, prefix + 'body': comment.body,
            })
        return self.client.post(self.url, {**data, **fields})

    def test_assignment_completion_and_reopen_use_workflow(self):
        self.assertEqual(self.edit(assign_to=self.worker.pk).status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.assignee_id, self.worker.pk)
        self.assertEqual(self.ticket.status, Ticket.Status.ASSIGNED)
        self.assertEqual(self.edit(next_status=Ticket.Status.IN_PROGRESS).status_code, 200)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.ASSIGNED)
        self.ticket.apply_status(Ticket.Status.IN_PROGRESS, self.worker)
        self.assertEqual(self.edit(next_status=Ticket.Status.DONE, comment='Готово').status_code, 200)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertFalse(self.ticket.comments.exists())
        self.ticket.apply_status(Ticket.Status.DONE, self.worker, 'Готово')
        self.assertEqual(self.ticket.comments.get().body, 'Готово')
        reopened = self.edit(next_status=Ticket.Status.IN_PROGRESS, comment='Ещё раз')
        self.assertEqual(reopened.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(list(self.ticket.comments.values_list('body', flat=True)), ['Готово', 'Ещё раз'])

    def test_raw_status_and_assignee_cannot_overwrite_workflow_fields(self):
        response = self.edit(status=Ticket.Status.DONE, assignee=self.worker.pk, title='Новое название')
        self.assertEqual(response.status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.title, 'Новое название')
        self.assertEqual(self.ticket.status, Ticket.Status.NEW)
        self.assertIsNone(self.ticket.assignee_id)

    def test_priority_uses_the_same_history_and_review_boundary(self):
        self.assertEqual(self.edit(priority=Ticket.Priority.LOW).status_code, 302)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.priority, Ticket.Priority.LOW)
        self.assertEqual(self.ticket.comments.get().author, self.admin)
        self.ticket.assign_to(self.worker, self.admin)
        self.ticket.apply_status(Ticket.Status.IN_PROGRESS, self.worker)
        self.ticket.apply_status(Ticket.Status.DONE, self.worker, 'Лампа заменена')
        response = self.edit(priority=Ticket.Priority.HIGH)
        self.assertContains(response, 'Приоритет можно изменить только до передачи на приёмку.')
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.priority, Ticket.Priority.LOW)

    def test_invalid_inline_does_not_apply_an_assignment(self):
        response = self.edit(assign_to=self.worker.pk, **{
            'comments-TOTAL_FORMS': 1, 'comments-0-author': str(self.admin.pk),
            'comments-0-comment_type': 'PUB', 'comments-0-body': '',
        })
        self.assertEqual(response.status_code, 200)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.NEW)
        self.assertIsNone(self.ticket.assignee_id)
