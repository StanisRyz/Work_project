from datetime import timedelta
from functools import partial
from tempfile import TemporaryDirectory
from threading import Barrier
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department, UserProfile
from ecosystem.testing import run_database_workers
from ecosystem.workdays import add_working_days
from notifications.models import Notification
from references.models import TaskStatus
from smk.models import SmkCorrectiveAction, SmkHistoryEvent, SmkSource
from smk.selectors import build_smk_list_state, get_source_detail
from tasks.models import Task
from tasks.services import TaskWorkflowError, replace_task_assignees


class DelegatedCorrectiveActionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.department = Department.objects.get(code='SMK')
        cls.other_department = Department.objects.create(code='DEV_TEST', name='Учебное отделение')
        cls.writer = cls.employee('writer', UserProfile.Role.SMK, cls.department)
        cls.author = cls.employee('author', UserProfile.Role.OTK, cls.department)
        cls.extra = cls.employee('extra', UserProfile.Role.OTK, cls.other_department)
        cls.admin = cls.employee('admin', UserProfile.Role.ADMIN, cls.department)
        cls.inactive = cls.employee('inactive', UserProfile.Role.OTK, cls.department)
        cls.inactive.userprofile.is_active = False
        cls.inactive.userprofile.save(update_fields=['is_active'])

    @staticmethod
    def employee(username, role, department):
        user = User.objects.create_user(username)
        user.userprofile.role = role
        user.userprofile.department = department
        user.userprofile.save()
        return user

    def record_data(self, **changes):
        data = {
            'submission_key': str(uuid4()),
            'origin': SmkSource.Origin.INTERNAL_AUDIT,
            'audit_date': timezone.localdate().isoformat(),
            'department': self.department.pk,
            'confirmed': '1',
            'nonconformities-TOTAL_FORMS': '1',
            'nonconformities-0-text': 'В протоколе поверки отсутствует обязательная запись',
            'nonconformities-0-delegate': '1',
            'nonconformities-0-design_author': self.author.pk,
            'nonconformities-0-design_department': self.department.pk,
            'actions-TOTAL_FORMS': '1',
        }
        data.update(changes)
        return data

    def create_delegated_record(self, **changes):
        self.client.force_login(self.writer)
        response = self.client.post(reverse('smk:create'), self.record_data(**changes))
        source = SmkSource.objects.get()
        self.assertRedirects(response, reverse('smk:detail', args=[source.pk]))
        return source, source.tasks.get(source_type=Task.SourceType.SMK_DESIGN)

    def result_data(self, **changes):
        data = {
            'text': 'Обновить лист поверки и проверить журналы за неделю',
            'due_date': (timezone.localdate() + timedelta(days=9)).isoformat(),
            'extra_users': [self.extra.pk],
            'extra_departments': [self.other_department.pk],
        }
        data.update(changes)
        return data

    def test_full_route_and_replays(self):
        self.client.force_login(self.writer)
        url = reverse('smk:create')
        data = self.record_data()
        self.assertContains(
            self.client.post(url, {**data, 'confirmed': ''}), 'Разработка КМ поручена',
        )
        self.assertFalse(SmkSource.objects.exists())
        response = self.client.post(url, data)
        source = SmkSource.objects.get()
        self.assertRedirects(response, reverse('smk:detail', args=[source.pk]))
        self.assertEqual(self.client.post(url, data).url, response.url)
        self.assertEqual(SmkSource.objects.count(), 1)
        design = source.tasks.get()
        self.assertEqual(design.source_type, Task.SourceType.SMK_DESIGN)
        self.assertEqual(design.smk_design_finding_id, source.current_non_conformities.get().pk)
        self.assertEqual(design.due_date, add_working_days(timezone.localdate(), 2))
        self.assertFalse(source.current_actions.exists())
        self.assertEqual(
            list(Notification.objects.filter(related_task=design).values_list('recipient_id', flat=True)),
            [self.author.pk],
        )

        self.client.force_login(self.author)
        self.assertContains(self.client.get(reverse('tasks:list'), {
            'tab': 'my', 'source_type': 'SMK_DESIGN',
        }), reverse('tasks:detail', args=[design.pk]))
        detail = self.client.get(reverse('tasks:detail', args=[design.pk]))
        self.assertContains(detail, 'Автор мероприятия')
        self.assertNotContains(detail, reverse('tasks:complete', args=[design.pk]))
        self.assertNotContains(detail, reverse('tasks:add_attachment', args=[design.pk]))
        complete_url = reverse('tasks:complete_smk_design', args=[design.pk])
        result = self.result_data()
        self.assertRedirects(
            self.client.post(complete_url, result), reverse('tasks:detail', args=[design.pk]),
        )
        self.assertEqual(self.client.post(complete_url, self.result_data(text='Другой текст')).status_code, 302)
        design.refresh_from_db()
        self.assertEqual(design.status.code, 'COMPLETED')
        self.assertEqual(design.completed_by, self.author)
        action = source.current_actions.get()
        self.assertEqual(action.non_conformity, design.smk_design_finding)
        self.assertEqual(action.task_text, result['text'])
        self.assertEqual(action.due_date.isoformat(), result['due_date'])
        self.assertFalse(action.split_for_assignees)
        execution = action.tasks.get()
        self.assertEqual(execution.source_type, Task.SourceType.SMK)
        self.assertTrue(execution.requires_attachment)
        self.assertIsNone(execution.individual_assignee_id)
        self.assertCountEqual(execution.assignees.values_list('user_id', flat=True), [self.author.pk, self.extra.pk])
        self.assertCountEqual(Notification.objects.filter(related_task=execution).values_list('recipient_id', flat=True),
                              [self.author.pk, self.extra.pk])
        self.assertEqual(source.history_events.filter(event_type=SmkHistoryEvent.EventType.DESIGN_ASSIGNED).count(), 1)
        self.assertEqual(source.history_events.filter(event_type=SmkHistoryEvent.EventType.DESIGN_COMPLETED).count(), 1)
        self.assertEqual(get_source_detail(source)['progress'], {'done': 0, 'total': 1})
        self.assertContains(self.client.get(response.url), result['text'])
        self.client.force_login(self.extra)
        self.assertContains(self.client.get(reverse('tasks:list'), {'tab': 'my'}), result['text'])
        self.assertEqual(
            self.client.post(reverse('tasks:complete', args=[execution.pk]), {'execution_comment': 'Готово'}).status_code, 400,
        )
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            response = self.client.post(reverse('tasks:add_attachment', args=[execution.pk]), {
                'file': SimpleUploadedFile('confirmation.pdf', b'%PDF-1.4 ', 'application/pdf'),
            })
            self.assertEqual(response.status_code, 302)
            self.assertEqual(self.client.post(reverse('tasks:complete', args=[execution.pk]), {
                'execution_comment': 'Приложен результат',
            }).status_code, 302)
        self.assertEqual(get_source_detail(source)['progress'], {'done': 1, 'total': 1})
        self.assertEqual(build_smk_list_state({'tab': 'completed'})['sources'][0]['source'], source)
        self.client.force_login(self.writer)
        self.client.post(reverse('smk:archive', args=[source.pk]))
        source.refresh_from_db()
        self.assertTrue(source.is_archived)
        self.client.post(reverse('tasks:reopen', args=[execution.pk]), {
            'reopen_reason': 'Попытка вернуть архивную задачу',
        })
        execution.refresh_from_db()
        self.assertEqual(execution.status.code, 'COMPLETED')

    def test_invalid_author_and_manual_measure_for_delegated_finding_rejected(self):
        self.client.force_login(self.writer)
        for changes in (
            {'submission_key': ''},
            {'nonconformities-0-design_author': ''},
            {'nonconformities-0-design_author': self.inactive.pk},
            {'nonconformities-0-design_department': self.other_department.pk},
            {'nonconformities-0-text': ' '},
            {
                'actions-0-text': 'Не должно дублироваться',
                'actions-0-due_date': timezone.localdate().isoformat(),
                'actions-0-non_conformity': '0',
                'actions-0-assignees': [self.author.pk],
                'actions-0-assignee_departments': [self.department.pk],
            },
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post(reverse('smk:create'), self.record_data(**changes)).status_code, 400)
        self.assertFalse(SmkSource.objects.exists())

    def test_only_design_author_may_submit_structured_result(self):
        source, design = self.create_delegated_record()
        url = reverse('tasks:complete_smk_design', args=[design.pk])
        for user in (self.admin, self.writer, self.extra):
            self.client.force_login(user)
            self.assertNotContains(self.client.get(reverse('tasks:detail', args=[design.pk])), url)
            self.assertEqual(self.client.post(url, self.result_data()).status_code, 404)
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(reverse('tasks:complete', args=[design.pk]), {
            'execution_comment': 'Обход формы',
        }).status_code, 400)
        with self.assertRaises(TaskWorkflowError):
            replace_task_assignees(design, [self.extra])
        for changes in (
            {'text': '  '}, {'due_date': ''}, {'due_date': '2027-02-30'},
            {'extra_users': [self.author.pk], 'extra_departments': [self.department.pk]},
            {'extra_users': [self.inactive.pk], 'extra_departments': [self.department.pk]},
            {'extra_users': [self.extra.pk], 'extra_departments': [self.department.pk]},
            {'extra_users': [self.extra.pk], 'extra_departments': []},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.client.post(url, self.result_data(**changes)).status_code, 400)
        self.assertFalse(source.current_actions.exists())
        response = self.client.post(url, self.result_data(
            extra_users=[''], extra_departments=[''], author_id=self.extra.pk, split_for_assignees='1',
        ))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(list(source.current_actions.get().assignees.values_list('user_id', flat=True)),
                         [self.author.pk])
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse('tasks:reopen', args=[design.pk]), {
            'reopen_reason': 'Повторная разработка',
        }).status_code, 302)
        design.refresh_from_db()
        self.assertEqual(design.status.code, 'COMPLETED')
        self.assertEqual(SmkCorrectiveAction.objects.count(), 1)

    def test_pending_design_blocks_completed_tab_and_archiving(self):
        source, design = self.create_delegated_record(**{
            'nonconformities-TOTAL_FORMS': '2',
            'nonconformities-1-text': 'Несоответствие с готовым мероприятием',
            'actions-0-text': 'Обновить чек-лист',
            'actions-0-due_date': timezone.localdate().isoformat(),
            'actions-0-non_conformity': '1',
            'actions-0-assignees': [self.author.pk],
            'actions-0-assignee_departments': [self.department.pk],
        })
        execution = source.tasks.get(source_type=Task.SourceType.SMK)
        self.client.force_login(self.author)
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            self.client.post(reverse('tasks:add_attachment', args=[execution.pk]), {
                'file': SimpleUploadedFile('confirmation.pdf', b'%PDF-1.4 ', 'application/pdf'),
            })
            self.assertEqual(self.client.post(reverse('tasks:complete', args=[execution.pk]), {
                'execution_comment': 'Чек-лист обновлён',
            }).status_code, 302)

        self.client.force_login(self.writer)
        work = build_smk_list_state({'tab': 'work'})
        self.assertEqual(work['sources'][0]['progress'], {'done': 1, 'total': 1})
        self.assertEqual(work['sources'][0]['state']['label'], 'Ожидает разработки КМ')
        self.assertEqual(work['tab_counts']['completed'], 0)
        archive_url = reverse('smk:archive', args=[source.pk])
        self.assertNotContains(self.client.get(reverse('smk:detail', args=[source.pk])), archive_url)
        self.client.post(archive_url)
        source.refresh_from_db()
        self.assertFalse(source.is_archived)
        self.client.force_login(self.author)
        self.assertEqual(self.client.post(reverse('tasks:complete_smk_design', args=[design.pk]), self.result_data()).status_code, 302)
        self.client.force_login(self.writer)
        self.client.post(archive_url)
        source.refresh_from_db()
        self.assertFalse(source.is_archived)
        self.assertEqual(get_source_detail(source)['progress'], {'done': 1, 'total': 2})

    def test_stale_and_forged_edit_cannot_overwrite_design(self):
        source, design = self.create_delegated_record()
        edit_url = reverse('smk:edit', args=[source.pk])
        edit_data = self.record_data(**{
            'source_version': source.updated_at.isoformat(),
            'nonconformities-0-id': design.smk_design_finding_id,
            'nonconformities-0-delegate': '',
            'nonconformities-0-design_author': '',
            'nonconformities-0-design_department': '',
        })
        for changes in (
            {'nonconformities-0-id': ''},
            {'nonconformities-0-text': 'Изменённое несоответствие'},
            {'nonconformities-0-delegate': '1', 'nonconformities-0-design_author': self.extra.pk},
        ):
            self.assertEqual(self.client.post(edit_url, {**edit_data, **changes}).status_code, 400)
        self.client.force_login(self.author)
        self.client.post(reverse('tasks:complete_smk_design', args=[design.pk]), self.result_data())
        self.client.force_login(self.writer)
        self.assertEqual(self.client.post(edit_url, edit_data).status_code, 400)
        source.refresh_from_db()
        action = source.current_actions.get()
        self.assertEqual(self.client.post(edit_url, {
            **edit_data, 'source_version': source.updated_at.isoformat(),
            'actions-0-id': action.pk, 'actions-0-text': action.task_text,
            'actions-0-due_date': action.due_date.isoformat(),
            'actions-0-assignees': [self.author.pk],
            'actions-0-assignee_departments': [self.department.pk],
        }).status_code, 400)
        self.assertEqual(self.client.post(edit_url, {
            **edit_data, 'source_version': source.updated_at.isoformat(),
            'audit_date': (timezone.localdate() - timedelta(days=1)).isoformat(),
        }).status_code, 302)
        self.assertEqual(source.current_actions.get().task_text, self.result_data()['text'])
        self.assertEqual(source.tasks.count(), 2)

    def test_adding_delegation_to_an_existing_record_uses_edit_version(self):
        self.client.force_login(self.writer)
        data = self.record_data(**{
            'nonconformities-0-delegate': '',
            'actions-0-text': 'Штатное мероприятие',
            'actions-0-due_date': timezone.localdate().isoformat(),
            'actions-0-assignees': [self.author.pk, self.extra.pk],
            'actions-0-assignee_departments': [self.department.pk, self.other_department.pk],
            'actions-0-split_for_assignees': '1',
        })
        self.assertEqual(self.client.post(reverse('smk:create'), data).status_code, 302)
        source = SmkSource.objects.get()
        found = source.current_non_conformities.get()
        action = source.current_actions.get()
        task_ids = list(action.tasks.values_list('pk', flat=True))
        self.assertEqual(len(task_ids), 2)
        data.update({
            'source_version': source.updated_at.isoformat(),
            'actions-0-id': action.pk,
            'nonconformities-0-id': found.pk,
            'nonconformities-TOTAL_FORMS': '2',
            'nonconformities-1-text': 'Несоответствие, обнаруженное при проверке',
            'nonconformities-1-delegate': '1',
            'nonconformities-1-design_author': self.extra.pk,
            'nonconformities-1-design_department': self.other_department.pk,
        })
        edit_url = reverse('smk:edit', args=[source.pk])
        self.assertEqual(self.client.post(edit_url, data).status_code, 302)
        self.assertEqual(self.client.post(edit_url, data).status_code, 400)
        self.assertEqual(source.tasks.filter(source_type=Task.SourceType.SMK_DESIGN).count(), 1)
        self.assertCountEqual(source.current_actions.get().tasks.values_list('pk', flat=True), task_ids)


class ConcurrentDelegatedCorrectiveActionTest(TransactionTestCase):
    def parallel_posts(self, url, user, payloads):
        start = Barrier(len(payloads), timeout=15)

        def post(payload):
            client = Client()
            client.force_login(user)
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid()')
                backend_pid = cursor.fetchone()[0]
            start.wait()
            response = client.post(url, payload)
            return backend_pid, (response.status_code, response.headers.get('Location'))

        results = run_database_workers(partial(post, payload) for payload in payloads)
        self.assertEqual(len({pid for pid, _ in results}), len(payloads))
        return [response for _, response in results]

    @skipUnlessDBFeature('has_select_for_update')
    def test_parallel_create_and_parallel_completion_converge(self):
        TaskStatus.objects.get_or_create(code='IN_PROGRESS', defaults={'name': 'В работе'})
        TaskStatus.objects.get_or_create(code='COMPLETED', defaults={'name': 'Выполнено'})
        department = Department.objects.create(code='RACE_SMK', name='Проверочное подразделение')
        writer = DelegatedCorrectiveActionTests.employee('race_writer', UserProfile.Role.SMK, department)
        author = DelegatedCorrectiveActionTests.employee('race_author', UserProfile.Role.OTK, department)
        today = timezone.localdate().isoformat()
        create_data = {
            'confirmed': '1', 'submission_key': str(uuid4()),
            'origin': SmkSource.Origin.INTERNAL_AUDIT, 'audit_date': today,
            'department': department.pk,
            'nonconformities-TOTAL_FORMS': '1',
            'nonconformities-0-text': 'Параллельная отправка',
            'nonconformities-0-delegate': '1',
            'nonconformities-0-design_author': author.pk,
            'nonconformities-0-design_department': department.pk,
            'actions-TOTAL_FORMS': '0',
        }
        results = self.parallel_posts(reverse('smk:create'), writer, [create_data, create_data])
        self.assertEqual([status for status, _ in results], [302, 302], results)
        source = SmkSource.objects.get()
        self.assertEqual(results, [(302, reverse('smk:detail', args=[source.pk]))] * 2)
        design = source.tasks.get()
        results = self.parallel_posts(reverse('tasks:complete_smk_design', args=[design.pk]), author, [
            {'text': 'Первый вариант', 'due_date': today},
            {'text': 'Второй вариант', 'due_date': today},
        ])
        self.assertEqual(results, [(302, reverse('tasks:detail', args=[design.pk]))] * 2)
        action = source.current_actions.get()
        self.assertIn(action.task_text, ('Первый вариант', 'Второй вариант'))
        design.refresh_from_db()
        self.assertEqual(design.execution_comment, action.task_text)
        self.assertEqual(Notification.objects.filter(related_task=action.tasks.get()).count(), 1)
        self.assertEqual(source.history_events.filter(event_type=SmkHistoryEvent.EventType.DESIGN_COMPLETED).count(), 1)
