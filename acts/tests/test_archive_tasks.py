from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from accounts.roles import get_user_roles
from acts.models import ActCorrectiveAction, ActRootAnalysis
from acts.selectors import attach_archive_tasks
from references.models import TaskStatus
from tasks.models import Task

from .test_live import ActLiveMixin


class ArchiveTaskTests(ActLiveMixin, TestCase):
    def setUp(self):
        self.client.force_login(self.manager)
        self.act = self.make_act('ARCHIVED', number='АОК-001')
        self.empty = self.make_act('ARCHIVED', number='АОК-002')

    def task(self, act, source, text, status=None, days=0, **kwargs):
        return Task.objects.create(
            act=act, source_type=source, task_text=text, created_by=self.otk,
            status=status or self.in_progress, department=self.department,
            due_date=timezone.localdate() + timedelta(days=days), **kwargs,
        )

    def test_same_readable_work_as_activities_except_cancelled(self):
        root = ActRootAnalysis.objects.create(act=self.act, root_cause='Причина')
        action = ActCorrectiveAction.objects.create(
            root_analysis=root, comment='Контроль', department=self.department,
            due_date=timezone.localdate(), split_for_assignees=True,
        )
        for user in (self.otk, self.other_otk):
            self.task(self.act, 'ACT', 'Контроль', source_action=action,
                      root_analysis=root, individual_assignee=user)
        self.task(self.act, 'ACT_REJECTION', 'Перепланировать', days=1)
        journal = self.task(self.act, 'ACT_JOURNAL', 'Занести в журнал запись о решении КО')
        printed = self.task(self.act, 'ACT_PRINT', 'Распечатать', self.completed_status, days=-1)
        self.task(self.act, 'ACT_WORKFLOW', 'Маршрут', workflow_stage='KO_REVIEW')
        cancelled, _ = TaskStatus.objects.get_or_create(
            code='CANCELLED', defaults={'name': 'Отменена', 'is_final': True},
        )
        self.task(self.empty, 'ACT_PRINT', 'Отменённая печать', cancelled)
        for params, columns in (({}, 6), ({'sort': 'number'}, 8)):
            response = self.client.get(reverse('acts:list'), {'scope': 'archive', **params})
            self.assertContains(response, 'data-act-tasks-toggle', count=1)
            self.assertContains(response, f'colspan="{columns}"')
            self.assertContains(response, '1 из 5')
            self.assertContains(response, reverse('tasks:detail', args=[journal.pk]))
            self.assertContains(response, reverse('tasks:detail', args=[printed.pk]))
            self.assertNotContains(response, 'Отменённая печать')
            self.assertNotContains(response, '>Маршрут<')
            html = response.content.decode()
            self.assertLess(html.index('Распечатать'), html.index('Контроль'))
            self.assertLess(html.index('Контроль'), html.index('Перепланировать'))

    def test_fragment_recounts_and_other_tabs_have_no_task_column(self):
        task = self.task(self.act, 'ACT_PRINT', 'Печать')
        url = reverse('acts:list_fragment')
        for scope in ('my', 'all'):
            self.assertNotIn('act-tasks-cell', self.client.get(url, {'scope': scope}).json()['results_html'])
        for status, expected in ((self.in_progress, 0), (self.completed_status, 1), (self.in_progress, 0)):
            task.status = status
            task.save(update_fields=['status'])
            html = self.client.get(url, {'scope': 'archive'}).json()['results_html']
            self.assertIn(f'{expected} из 1', html)

    def test_one_query_for_multiple_acts_including_status(self):
        for act in (self.act, self.empty):
            self.task(act, 'ACT_PRINT', 'Печать')
        get_user_roles(self.manager)  # Already cached by the registry permission checks.
        with self.assertNumQueries(1):
            attach_archive_tasks([self.act, self.empty], self.manager)
            for act in (self.act, self.empty):
                self.assertEqual(act.archive_tasks[0].status.code, 'IN_PROGRESS')

    def test_inaccessible_and_off_page_tasks_are_absent(self):
        self.task(self.act, 'ACT_PRINT', 'Закрытая печать')
        self.client.force_login(self.make_user('restricted_to', UserProfile.Role.TO_TR))
        for route in ('acts:list', 'acts:list_fragment'):
            response = self.client.get(reverse(route), {'scope': 'archive'})
            self.assertNotContains(response, 'Закрытая печать')
        self.client.force_login(self.manager)
        for i in range(29):
            self.make_act('ARCHIVED', number=f'АОК-{i + 3:03d}')
        url = reverse('acts:list')
        self.assertNotContains(self.client.get(url, {'scope': 'archive'}), 'Закрытая печать')
        self.assertContains(self.client.get(url, {'scope': 'archive', 'page': 2}), 'Закрытая печать')
