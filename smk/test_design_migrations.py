from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class SmkDesignMigrationTests(TransactionTestCase):
    old = [('smk', '0012_delegated_corrective_actions'), ('tasks', '0023_smk_design_task')]

    def setUp(self):
        executor = MigrationExecutor(connection)
        self.current = executor.loader.graph.leaf_nodes()
        self.legacy = [target for target in self.current if target[0] not in {'smk', 'tasks'}] + self.old
        self.legacy_apps = self.migrate(self.legacy)
        apps = self.legacy_apps
        self.owner = apps.get_model('auth', 'User').objects.create(username='migration_owner')
        self.author = apps.get_model('auth', 'User').objects.create(username='migration_author')
        self.department = apps.get_model('accounts', 'Department').objects.create(
            name='Учебный отдел миграции', code='MIGRATION_SMK_DESIGN',
        )
        status = apps.get_model('references', 'TaskStatus')
        self.statuses = {code: status.objects.get_or_create(code=code, defaults={'name': code})[0]
                         for code in ('IN_PROGRESS', 'COMPLETED', 'CANCELLED')}
        self.today = timezone.localdate()
        self.now = timezone.now()
        self.source = apps.get_model('smk', 'SmkSource').objects.create(
            origin='INTERNAL_AUDIT', department_id=self.department.pk,
            audit_date=self.today, created_by_id=self.owner.pk,
        )

    def tearDown(self):
        self.migrate(self.current)
        super().tearDown()

    @staticmethod
    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    def finding(self, order):
        return self.legacy_apps.get_model('smk', 'SmkNonConformity').objects.create(
            source_id=self.source.pk, text=f'Несоответствие {order}', display_order=order,
        )

    def design_task(self, finding, code):
        apps = self.legacy_apps
        completed = code == 'COMPLETED'
        cancelled = code == 'CANCELLED'
        task = apps.get_model('tasks', 'Task').objects.create(
            source_type='SMK_DESIGN', smk_source_id=self.source.pk, smk_design_finding_id=finding.pk,
            individual_assignee_id=self.author.pk, department_id=self.department.pk,
            created_by_id=self.owner.pk, task_text=f'Разработка {finding.text}',
            due_date=self.today + timedelta(days=2), status_id=self.statuses[code].pk,
            execution_comment='Результат разработки' if completed else '',
            completed_by_id=self.author.pk if completed else None,
            completed_at=self.now if completed else None,
            cancelled_by_id=self.owner.pk if cancelled else None,
            cancelled_at=self.now if cancelled else None,
            cancellation_reason='Учебная историческая причина' if cancelled else '',
        )
        apps.get_model('tasks', 'TaskAssignee').objects.create(task_id=task.pk, user_id=self.author.pk)
        return task

    def execution(self, finding, *, order=0, text='Результат разработки'):
        apps = self.legacy_apps
        action = apps.get_model('smk', 'SmkCorrectiveAction').objects.create(
            source_id=self.source.pk, non_conformity_id=finding.pk, task_text=text,
            due_date=self.today + timedelta(days=6), department_id=self.department.pk, display_order=order,
        )
        apps.get_model('smk', 'SmkActionAssignee').objects.create(action_id=action.pk, user_id=self.author.pk)
        task = apps.get_model('tasks', 'Task').objects.create(
            source_type='SMK', smk_source_id=self.source.pk, smk_action_id=action.pk,
            department_id=self.department.pk, created_by_id=self.author.pk, task_text=action.task_text,
            due_date=action.due_date, status_id=self.statuses['IN_PROGRESS'].pk, requires_attachment=True,
        )
        apps.get_model('tasks', 'TaskAssignee').objects.create(task_id=task.pk, user_id=self.author.pk)
        return action, task

    @staticmethod
    def facts(apps, ids):
        tasks = apps.get_model('tasks', 'Task').objects.filter(pk__in=ids).order_by('pk')
        return list(tasks.values_list(
            'pk', 'individual_assignee_id', 'department_id', 'due_date', 'status_id', 'execution_comment',
            'created_at', 'updated_at', 'completed_by_id', 'completed_at', 'cancelled_by_id', 'cancelled_at',
            'cancellation_reason',
        ))

    def test_round_trip_preserves_legacy_tasks_and_exact_result(self):
        completed_finding, pending_finding, cancelled_finding = (self.finding(index) for index in range(3))
        completed = self.design_task(completed_finding, 'COMPLETED')
        pending = self.design_task(pending_finding, 'IN_PROGRESS')
        cancelled = self.design_task(cancelled_finding, 'CANCELLED')
        action, execution = self.execution(completed_finding)
        apps = self.legacy_apps
        attachment = apps.get_model('tasks', 'TaskAttachment').objects.create(
            task_id=execution.pk, file='tasks/attachments/historical.pdf', original_name='historical.pdf',
        )
        notification = apps.get_model('notifications', 'Notification').objects.create(
            recipient_id=self.author.pk, related_task_id=completed.pk, source_type='TASK',
            event_type='SMK_TASK_ASSIGNED', message='Учебное уведомление', title='СМК', deduplication_key='migration-snapshot',
        )
        event = apps.get_model('smk', 'SmkHistoryEvent').objects.create(
            source_id=self.source.pk, actor_id=self.author.pk, event_type='DESIGN_COMPLETED', message='Учебная история',
        )
        ids = [completed.pk, pending.pk, cancelled.pk, execution.pk]
        expected = self.facts(apps, ids)
        new = self.migrate(self.current)
        self.assertEqual(self.facts(new, ids), expected)
        for task, finding, result in ((completed, completed_finding, action.pk),
                                      (pending, pending_finding, None), (cancelled, cancelled_finding, None)):
            link = new.get_model('smk', 'SmkActionDesign').objects.get(task__pk=task.pk)
            self.assertEqual((link.finding_id, link.result_id), (finding.pk, result))
        old = self.migrate(self.legacy)
        self.assertEqual(self.facts(old, ids), expected)
        self.assertCountEqual(old.get_model('tasks', 'Task').objects.filter(pk__in=ids).values_list('smk_design_finding_id', flat=True),
                              [completed_finding.pk, pending_finding.pk, cancelled_finding.pk, None])
        self.assertEqual(old.get_model('tasks', 'TaskAssignee').objects.filter(task_id__in=ids, user_id=self.author.pk).count(), 4)
        self.assertEqual(old.get_model('tasks', 'TaskAttachment').objects.get(pk=attachment.pk).task_id, execution.pk)
        self.assertEqual(old.get_model('notifications', 'Notification').objects.get(pk=notification.pk).related_task_id, completed.pk)
        self.assertTrue(old.get_model('smk', 'SmkHistoryEvent').objects.filter(pk=event.pk).exists())

    def test_ambiguous_legacy_result_aborts_before_losing_task_link(self):
        finding = self.finding(0)
        task = self.design_task(finding, 'COMPLETED')
        self.execution(finding)
        extra, execution = self.execution(finding, order=1)
        try:
            with self.assertRaisesRegex(RuntimeError, f'Legacy SMK design task {task.pk}, finding {finding.pk}'):
                self.migrate(self.current)
            old = self.legacy_apps.get_model('tasks', 'Task')
            self.assertEqual(old.objects.get(pk=task.pk).smk_design_finding_id, finding.pk)
            self.assertTrue(old.objects.filter(pk=execution.pk).exists())
        finally:
            self.legacy_apps.get_model('tasks', 'Task').objects.filter(pk=execution.pk).delete()
            self.legacy_apps.get_model('smk', 'SmkCorrectiveAction').objects.filter(pk=extra.pk).delete()

    def test_unrepresentable_reverse_preserves_new_schema_and_relationships(self):
        finding = self.finding(0)
        assignment = self.design_task(finding, 'IN_PROGRESS')
        other = self.finding(1)
        other_action, _ = self.execution(other, order=0, text='Ручное мероприятие соседней строки')
        # A refused reverse keeps tasks.0024, but any newer task migrations
        # have already been unapplied. Exercise that exact schema boundary.
        design_schema = [target for target in self.current if target[0] != 'tasks']
        new = self.migrate([*design_schema, ('tasks', '0024_smk_action_design_task')])
        design_model = new.get_model('smk', 'SmkActionDesign')
        task_model = new.get_model('tasks', 'Task')
        design = design_model.objects.get(task__pk=assignment.pk)
        extra_design = design_model.objects.create(finding_id=finding.pk, display_order=2)
        extra = task_model.objects.create(
            source_type='SMK_DESIGN', smk_source_id=self.source.pk, smk_design_id=extra_design.pk,
            individual_assignee_id=self.author.pk, department_id=self.department.pk,
            created_by_id=self.owner.pk, due_date=assignment.due_date, status_id=self.statuses['IN_PROGRESS'].pk,
        )
        with self.assertRaisesRegex(RuntimeError, 'multiple assignments'):
            self.migrate(self.legacy)
        self.assertEqual(task_model.objects.get(pk=extra.pk).smk_design_id, extra_design.pk)
        extra.delete()
        extra_design.delete()
        action_model = new.get_model('smk', 'SmkCorrectiveAction')
        action_model.objects.filter(pk=other_action.pk).update(non_conformity_id=finding.pk)
        with self.assertRaisesRegex(RuntimeError, 'manual measures'):
            self.migrate(self.legacy)
        self.assertEqual(task_model.objects.get(pk=assignment.pk).smk_design_id, design.pk)
        action_model.objects.filter(pk=other_action.pk).update(non_conformity_id=other.pk)
        design_model.objects.filter(pk=design.pk).update(display_order=0)
        with self.assertRaisesRegex(RuntimeError, 'display order 0 would become 1'):
            self.migrate(self.legacy)
        self.assertTrue(design_model.objects.filter(pk=design.pk, display_order=0).exists())
