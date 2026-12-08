from datetime import timedelta
from functools import partial
from io import BytesIO
from zipfile import ZipFile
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
from smk.models import SmkActionDesign, SmkCorrectiveAction, SmkHistoryEvent, SmkSource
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
            'actions-TOTAL_FORMS': '1',
            'actions-0-delegate': '1',
            'actions-0-non_conformity': '0',
            'actions-0-design_author': self.author.pk,
            'actions-0-design_department': self.department.pk,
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
            self.client.post(url, {**data, 'confirmed': ''}), 'Новых поручений на разработку',
        )
        self.assertFalse(SmkSource.objects.exists())
        response = self.client.post(url, data)
        source = SmkSource.objects.get()
        self.assertRedirects(response, reverse('smk:detail', args=[source.pk]))
        self.assertEqual(self.client.post(url, data).url, response.url)
        self.assertEqual(SmkSource.objects.count(), 1)
        design = source.tasks.get()
        self.assertEqual(design.source_type, Task.SourceType.SMK_DESIGN)
        self.assertEqual(design.smk_design.finding_id, source.current_non_conformities.get().pk)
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
        self.assertEqual(action.non_conformity, design.smk_design.finding)
        self.assertEqual(action.pk, design.smk_design.result_id)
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

    def test_invalid_design_rows_and_legacy_post_are_rejected(self):
        self.client.force_login(self.writer)
        for changes in (
            {'submission_key': ''},
            {'actions-0-design_author': ''},
            {'actions-0-design_author': self.inactive.pk},
            {'actions-0-design_department': self.other_department.pk},
            {'actions-0-non_conformity': ''},
            {'actions-0-non_conformity': '1'},
            {'actions-0-delegate': 'bad-mode'},
            {'actions-0-design_id': '999999'},
            {'actions-TOTAL_FORMS': '61'},
            {'nonconformities-0-delegate': '1'},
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

    def test_one_finding_accepts_manual_work_and_multiple_assignments(self):
        self.client.force_login(self.writer)
        manual_due = timezone.localdate() + timedelta(days=5)
        data = self.record_data(**{
            'nonconformities-TOTAL_FORMS': '2',
            'nonconformities-0-text': '',
            'nonconformities-1-text': 'В журнале отсутствуют результаты проверки',
            'actions-TOTAL_FORMS': '4',
            'actions-0-non_conformity': '1',
            'actions-1-text': 'Заполнить ручной чек-лист',
            'actions-1-due_date': manual_due.isoformat(),
            'actions-1-non_conformity': '1',
            'actions-1-assignees': [self.author.pk],
            'actions-1-assignee_departments': [self.department.pk],
            'actions-3-delegate': '1',
            'actions-3-non_conformity': '1',
            'actions-3-design_author': self.author.pk,
            'actions-3-design_department': self.department.pk,
        })
        create = reverse('smk:create')
        preview = self.client.post(create, {**data, 'confirmed': ''})
        self.assertContains(preview, 'data-smk-confirm-actions>1')
        self.assertContains(preview, 'data-smk-confirm-design-count>2')
        self.assertFalse(SmkSource.objects.exists())
        self.assertFalse(Task.objects.exists())
        self.assertEqual(self.client.post(create, data).status_code, 302)
        source = SmkSource.objects.get()
        finding = source.current_non_conformities.get()
        manual_task = source.tasks.get(source_type=Task.SourceType.SMK)
        self.assertEqual(manual_task.smk_action.non_conformity_id, finding.pk)
        first, second = source.tasks.filter(source_type=Task.SourceType.SMK_DESIGN).order_by('pk')
        self.assertNotEqual(first.smk_design_id, second.smk_design_id)
        for task in (first, second):
            self.assertEqual(task.smk_design.finding_id, finding.pk)
            self.assertEqual(task.individual_assignee_id, self.author.pk)
            self.assertEqual(Notification.objects.filter(related_task=task, recipient=self.author).count(), 1)

        registry = reverse('smk:list')
        row = self.client.get(registry).context['sources'][0]
        self.assertEqual(row['progress'], {'done': 0, 'total': 1})
        self.assertEqual(row['next_due_date'], manual_due)
        self.assertEqual(row['state']['label'], 'Ожидает разработки КМ')

        self.client.force_login(self.author)
        text = self.result_data()['text']
        self.assertEqual(self.client.post(reverse('tasks:complete_smk_design', args=[first.pk]), self.result_data()).status_code, 302)
        self.assertNotContains(self.client.get(reverse('tasks:detail', args=[second.pk])), text)
        self.assertContains(self.client.get(reverse('tasks:detail', args=[first.pk])), text)
        self.assertContains(self.client.get(reverse('smk:detail', args=[source.pk])), 'Ожидает разработки КМ')
        self.assertContains(self.client.get(reverse('smk:detail', args=[source.pk])), 'КМ разработано')
        row = self.client.get(registry).context['sources'][0]
        self.assertEqual(row['progress'], {'done': 0, 'total': 2})
        self.assertEqual(row['next_due_date'], manual_due)
        self.assertEqual(row['state']['label'], 'Ожидает разработки КМ')
        download = self.client.get(registry, {'export': 'xlsx'})
        with ZipFile(BytesIO(download.content)) as archive:
            sheet = archive.read('xl/worksheets/sheet1.xml').decode()
        self.assertIn('0 из 2', sheet)
        self.assertIn(manual_due.strftime('%d.%m.%Y'), sheet)
        self.assertIn('Ожидает разработки КМ', sheet)

        self.assertEqual(self.client.post(reverse('tasks:complete_smk_design', args=[second.pk]), self.result_data(
            text='Проверить другой комплект документов',
        )).status_code, 302)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertNotEqual(first.smk_design.result_id, second.smk_design.result_id)
        self.assertEqual(source.current_actions.count(), 3)
        self.assertContains(self.client.get(reverse('tasks:detail', args=[first.pk])), text)
        self.assertNotContains(self.client.get(reverse('tasks:detail', args=[second.pk])), text)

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

    def test_historical_cancelled_design_stays_unfinished_without_result(self):
        source, design = self.create_delegated_record()
        cancelled, _ = TaskStatus.objects.get_or_create(code='CANCELLED', defaults={'name': 'Отменена', 'is_final': True})
        Task.objects.filter(pk=design.pk).update(status=cancelled, cancellation_reason='Историческая отмена')
        self.assertContains(self.client.get(reverse('smk:edit', args=[source.pk])), 'Разработка КМ отменена')
        self.assertContains(self.client.get(reverse('smk:detail', args=[source.pk])), 'Разработка КМ отменена')
        self.client.post(reverse('smk:archive', args=[source.pk]))
        source.refresh_from_db()
        self.assertFalse(source.is_archived)
        self.client.force_login(self.author)
        self.assertContains(self.client.get(reverse('tasks:detail', args=[design.pk])), 'Историческая отмена')
        self.assertEqual(self.client.post(reverse('tasks:complete_smk_design', args=[design.pk]), self.result_data()).status_code, 400)
        self.assertFalse(source.current_actions.exists())
        self.assertEqual(build_smk_list_state({})['sources'][0]['state']['label'], 'Ожидает разработки КМ')

    def test_pending_design_blocks_completed_tab_and_archiving(self):
        source, design = self.create_delegated_record(**{
            'actions-TOTAL_FORMS': '2',
            'actions-1-text': 'Обновить чек-лист',
            'actions-1-due_date': timezone.localdate().isoformat(),
            'actions-1-non_conformity': '0',
            'actions-1-assignees': [self.author.pk],
            'actions-1-assignee_departments': [self.department.pk],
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

        design.refresh_from_db()
        delegated_result = design.smk_design.result.tasks.get()
        self.client.force_login(self.author)
        with TemporaryDirectory() as media, self.settings(MEDIA_ROOT=media):
            self.client.post(reverse('tasks:add_attachment', args=[delegated_result.pk]), {
                'file': SimpleUploadedFile('confirmation.pdf', b'%PDF-1.4 ', 'application/pdf'),
            })
            self.assertEqual(self.client.post(reverse('tasks:complete', args=[delegated_result.pk]), {
                'execution_comment': 'Исполнено поручение',
            }).status_code, 302)
        self.client.force_login(self.writer)
        self.client.post(archive_url)
        source.refresh_from_db()
        self.assertTrue(source.is_archived)
        for task in (execution, delegated_result):
            self.client.post(reverse('tasks:reopen', args=[task.pk]), {'reopen_reason': 'Проверка возврата'})
            task.refresh_from_db()
        self.assertEqual(execution.status.code, 'IN_PROGRESS')
        self.assertEqual(delegated_result.status.code, 'COMPLETED')

    def test_stale_and_forged_edit_cannot_overwrite_design(self):
        source, design = self.create_delegated_record()
        edit_url = reverse('smk:edit', args=[source.pk])
        edit_data = self.record_data(**{
            'source_version': source.updated_at.isoformat(),
            'nonconformities-0-id': design.smk_design.finding_id,
            'actions-0-design_id': design.smk_design_id,
            'actions-0-delegate': '',
            'actions-0-design_author': '',
            'actions-0-design_department': '',
        })
        for changes in (
            {'nonconformities-0-id': ''},
            {'nonconformities-0-text': 'Изменённое несоответствие'},
            {'actions-0-delegate': '1', 'actions-0-design_author': self.extra.pk},
            {'actions-0-design_id': ''},
            {'actions-0-design_id': '999999'},
            {'actions-0-non_conformity': ''},
            {'source_version': ''},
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
            'actions-0-delegate': '',
            'actions-0-design_author': '',
            'actions-0-design_department': '',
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
            'actions-TOTAL_FORMS': '2',
            'actions-1-delegate': '1',
            'actions-1-non_conformity': '0',
            'actions-1-design_author': self.extra.pk,
            'actions-1-design_department': self.other_department.pk,
        })
        edit_url = reverse('smk:edit', args=[source.pk])
        self.assertEqual(self.client.post(edit_url, data).status_code, 302)
        self.assertEqual(self.client.post(edit_url, data).status_code, 400)
        self.assertEqual(source.tasks.filter(source_type=Task.SourceType.SMK_DESIGN).count(), 1)
        self.assertCountEqual(source.current_actions.get().tasks.values_list('pk', flat=True), task_ids)

        source.refresh_from_db()
        design = source.tasks.get(source_type=Task.SourceType.SMK_DESIGN)
        page = self.client.get(edit_url)
        self.assertContains(page, f'name="actions-1-design_id" value="{design.smk_design_id}"')
        self.assertEqual(self.client.post(edit_url, {
            **data, 'source_version': source.updated_at.isoformat(), 'actions-TOTAL_FORMS': '3',
            'actions-1-design_id': design.smk_design_id, 'actions-1-delegate': '',
            'actions-1-design_author': '', 'actions-1-design_department': '',
            'actions-2-text': 'Второе ручное мероприятие', 'actions-2-non_conformity': '0',
            'actions-2-due_date': timezone.localdate().isoformat(),
            'actions-2-assignees': [self.author.pk], 'actions-2-assignee_departments': [self.department.pk],
        }).status_code, 302)
        self.assertEqual(source.current_actions.count(), 2)
        self.assertCountEqual(action.tasks.values_list('pk', flat=True), task_ids)
        self.assertEqual(source.tasks.get(source_type=Task.SourceType.SMK_DESIGN).pk, design.pk)


class ConcurrentDelegatedCorrectiveActionTest(TransactionTestCase):
    def parallel_posts(self, user, requests):
        start = Barrier(len(requests), timeout=15)

        def post(url, payload):
            client = Client()
            client.force_login(user)
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_backend_pid()')
                backend_pid = cursor.fetchone()[0]
            start.wait()
            response = client.post(url, payload)
            return backend_pid, (response.status_code, response.headers.get('Location'))

        results = run_database_workers(partial(post, url, payload) for url, payload in requests)
        self.assertEqual(len({pid for pid, _ in results}), len(requests))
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
            'actions-TOTAL_FORMS': '1',
            'actions-0-delegate': '1',
            'actions-0-design_author': author.pk,
            'actions-0-design_department': department.pk,
            'actions-0-non_conformity': '0',
        }
        results = self.parallel_posts(writer, [(reverse('smk:create'), create_data)] * 2)
        self.assertEqual([status for status, _ in results], [302, 302], results)
        source = SmkSource.objects.get()
        self.assertEqual(results, [(302, reverse('smk:detail', args=[source.pk]))] * 2)
        design = source.tasks.get()
        complete_url = reverse('tasks:complete_smk_design', args=[design.pk])
        results = self.parallel_posts(author, [
            (complete_url, {'text': 'Первый вариант', 'due_date': today}),
            (complete_url, {'text': 'Второй вариант', 'due_date': today}),
        ])
        self.assertEqual(results, [(302, reverse('tasks:detail', args=[design.pk]))] * 2)
        action = source.current_actions.get()
        self.assertIn(action.task_text, ('Первый вариант', 'Второй вариант'))
        design.refresh_from_db()
        self.assertEqual(design.execution_comment, action.task_text)
        self.assertEqual(Notification.objects.filter(related_task=action.tasks.get()).count(), 1)
        self.assertEqual(source.history_events.filter(event_type=SmkHistoryEvent.EventType.DESIGN_COMPLETED).count(), 1)

        additional = {
            **create_data, 'submission_key': str(uuid4()), 'actions-TOTAL_FORMS': '2',
            'actions-1-delegate': '1', 'actions-1-non_conformity': '0',
            'actions-1-design_author': author.pk, 'actions-1-design_department': department.pk,
        }
        self.client.force_login(writer)
        response = self.client.post(reverse('smk:create'), additional)
        mixed = SmkSource.objects.get(delegation_submission_key=additional['submission_key'])
        self.assertRedirects(response, reverse('smk:detail', args=[mixed.pk]))
        assignments = list(mixed.tasks.order_by('pk'))
        submissions = [
            (reverse('tasks:complete_smk_design', args=[task.pk]), {'text': f'Результат {task.pk}', 'due_date': today})
            for task in assignments
        ]
        self.assertEqual(self.parallel_posts(author, submissions), [
            (302, reverse('tasks:detail', args=[task.pk])) for task in assignments
        ])
        for task in assignments:
            task.refresh_from_db()
            self.assertEqual(task.smk_design.result.task_text, f'Результат {task.pk}')
        self.assertEqual(SmkActionDesign.objects.filter(finding__source=mixed, result__isnull=False).count(), 2)
