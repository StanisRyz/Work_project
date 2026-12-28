from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


BEFORE = ('acts', '0032_actworkflowrouting_actworkflowresponsibility')
AFTER = ('acts', '0033_rl_decision_stage')
WORKSHOPS = ('acts', '0035_laboratory_journal_assignees')


class RlDecisionMigrationTests(TransactionTestCase):
    def test_existing_named_roster_and_open_work_survive_upgrade(self):
        def move(target):
            executor = MigrationExecutor(connection)
            executor.migrate([target])
            return MigrationExecutor(connection)._create_project_state(with_applied_migrations=True).apps

        def restore_schema():
            # Rolling back acts.0033 also unapplies dependent task migrations.
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())

        self.addCleanup(restore_schema)
        old = move(BEFORE)
        # Task migrations can be later than the oldest Act target. Use the
        # schema snapshot that was actually applied, including other apps.
        user = old.get_model('auth', 'User').objects.create(username='migration_rl_analyst')
        profile = old.get_model('accounts', 'UserProfile').objects.create(user_id=user.pk)
        responsibility = old.get_model('acts', 'ActWorkflowResponsibility')
        responsibility.objects.create(scope='TO_RL', profile_id=profile.pk)
        old.get_model('acts', 'ActWorkflowRouting').objects.update_or_create(
            pk=1, defaults={'enabled': True, 'revision': 7},
        )
        act_status = old.get_model('references', 'ActStatus')
        analysis, _ = act_status.objects.get_or_create(code='TO_ANALYSIS', defaults={'name': 'Проработка ТО'})
        created, _ = act_status.objects.get_or_create(code='CREATED_OTK', defaults={'name': 'Создан ОТК'})
        archived, _ = act_status.objects.get_or_create(code='ARCHIVED', defaults={'name': 'Архивирован'})
        defect_model = old.get_model('acts', 'ActDefect')
        history_model = old.get_model('acts', 'ActHistoryEvent')
        defect_type, _ = old.get_model('references', 'DefectType').objects.get_or_create(
            code='RL_MIGRATION_DEFECT', defaults={'name': 'Учебный дефект'},
        )
        task_status, _ = old.get_model('references', 'TaskStatus').objects.get_or_create(
            code='IN_PROGRESS', defaults={'name': 'В работе'},
        )
        act_model = old.get_model('acts', 'Act')
        date_value = date(2026, 4, 10)

        def prepare(workshops, status):
            act = act_model.objects.create(
                created_by_id=user.pk, status_id=status.pk, ko_round=2,
                to_root_cause='Сохранённая причина', due_date=date_value,
            )
            for workshop in workshops:
                defect_model.objects.create(
                    act_id=act.pk, workshop=workshop, detected_at=date_value,
                    defect_type_id=defect_type.pk, ko_decision='PROHIBIT_USE', ko_round=2,
                )
            return act.pk

        opened = prepare(['RL_SHOP', 'RL_SHOP'], analysis)
        mixed = prepare(['RL_SHOP', 'PIR_SHOP'], analysis)
        draft = prepare(['RL_SHOP'], created)
        archive = prepare(['RL_SHOP'], archived)
        event = history_model.objects.create(
            act_id=opened, event_type='SENT_TO_TO', message='Старый текст события',
        )
        task = old.get_model('tasks', 'Task').objects.create(
            act_id=opened, source_type='ACT_WORKFLOW', workflow_stage='TO_ANALYSIS',
            task_text='Старый текст задания', due_date=date_value, status_id=task_status.pk,
            created_by_id=user.pk,
        )
        old.get_model('tasks', 'TaskAssignee').objects.create(task_id=task.pk, user_id=user.pk)

        new = move(AFTER)
        routes = new.get_model('acts', 'ActWorkflowResponsibility')
        self.assertEqual(set(routes.objects.values_list('scope', 'profile_id')),
                         {('KO_RL', profile.pk), ('TO_RL', profile.pk)})
        self.assertEqual(new.get_model('acts', 'ActWorkflowRouting').objects.get().revision, 8)
        acts = new.get_model('acts', 'Act')
        self.assertEqual(set(acts.objects.filter(legacy_combined_to=True).values_list('pk', flat=True)),
                         {opened, archive})
        self.assertFalse(acts.objects.get(pk=mixed).legacy_combined_to)
        self.assertFalse(acts.objects.get(pk=draft).legacy_combined_to)
        saved = acts.objects.get(pk=opened)
        self.assertEqual((saved.status_id, saved.ko_round, saved.to_root_cause),
                         (analysis.pk, 2, 'Сохранённая причина'))
        self.assertEqual(new.get_model('acts', 'ActHistoryEvent').objects.get(pk=event.pk).message,
                         'Старый текст события')
        saved_task = new.get_model('tasks', 'Task').objects.get(pk=task.pk)
        self.assertEqual((saved_task.status_id, saved_task.task_text), (task_status.pk, 'Старый текст задания'))
        self.assertTrue(new.get_model('tasks', 'TaskAssignee').objects.filter(task_id=task.pk, user_id=user.pk).exists())

        upgraded = move(WORKSHOPS)
        settings = upgraded.get_model('acts', 'ActWorkflowRouting').objects.get()
        self.assertTrue(settings.enabled)
        self.assertEqual(settings.revision, 8)
        assignments = upgraded.get_model('acts', 'ActWorkflowResponsibility').objects
        self.assertEqual(set(assignments.values_list('scope', 'profile_id')),
                         {('KO_RL', profile.pk), ('TO_RL', profile.pk)})
        for scope in ('KO_LAB', 'TO_LAB', 'KO_TR', 'TO_TR', 'JOURNAL_LAB'):
            assignments.create(scope=scope, profile_id=profile.pk)
        rolled_back = move(AFTER)
        remaining = rolled_back.get_model('acts', 'ActWorkflowResponsibility').objects
        self.assertEqual(set(remaining.values_list('scope', 'profile_id')),
                         {('KO_RL', profile.pk), ('TO_RL', profile.pk)})
