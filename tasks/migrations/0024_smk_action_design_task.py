from collections import Counter

from django.db import migrations, models
from django.db.models import Max, Q
import django.db.models.deletion


def _check_pending_foreign_keys(schema_editor):
    # PostgreSQL must check the backfill's deferred FK events before this
    # atomic migration can alter the task table again in either direction.
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')


def _append_position(positions, actions, source_id):
    if source_id not in positions:
        latest = actions.filter(source_id=source_id, superseded_at__isnull=True).aggregate(
            latest=Max('display_order'),
        )['latest']
        positions[source_id] = 0 if latest is None else latest + 1
    position = positions[source_id]
    positions[source_id] += 1
    return position


def _compatible_results(actions, task, finding_id):
    # The old service stored the submitted text on the completed design task
    # and created one shared execution task with its author.
    return list(actions.filter(
        source_id=task.smk_source_id, non_conformity_id=finding_id, superseded_at__isnull=True,
        task_text=task.execution_comment, split_for_assignees=False,
        tasks__source_type='SMK', tasks__smk_source_id=task.smk_source_id,
        tasks__individual_assignee_id__isnull=True, tasks__requires_attachment=True,
        tasks__created_by_id=task.individual_assignee_id,
        assignees__user_id=task.individual_assignee_id,
    ).values_list('pk', 'display_order').distinct())


def forwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    tasks = apps.get_model('tasks', 'Task').objects.using(alias)
    actions = apps.get_model('smk', 'SmkCorrectiveAction').objects.using(alias)
    designs = apps.get_model('smk', 'SmkActionDesign').objects.using(alias)
    legacy = tasks.filter(source_type='SMK_DESIGN').select_related('status', 'smk_design_finding').order_by(
        'smk_source_id', 'smk_design_finding__display_order', 'pk',
    )
    next_positions = {}
    for task in legacy.iterator():
        finding = task.smk_design_finding
        status = task.status.code
        if finding.source_id != task.smk_source_id or finding.superseded_at or status not in {
            'IN_PROGRESS', 'COMPLETED', 'CANCELLED',
        }:
            raise RuntimeError(f'Legacy SMK design task {task.pk}: incompatible finding or status {status}')
        result = None
        if status == 'COMPLETED':
            candidates = _compatible_results(actions, task, finding.pk)
            if not task.execution_comment.strip() or len(candidates) != 1:
                raise RuntimeError(
                    f'Legacy SMK design task {task.pk}, finding {finding.pk}: '
                    f'expected one compatible result, found {[pk for pk, _ in candidates]}'
                )
            result, position = candidates[0]
        else:
            position = _append_position(next_positions, actions, task.smk_source_id)
        design = designs.create(finding_id=finding.pk, display_order=position, result_id=result)
        tasks.filter(pk=task.pk).update(smk_design_id=design.pk)
    _check_pending_foreign_keys(schema_editor)


def backwards(apps, schema_editor):
    alias = schema_editor.connection.alias
    tasks = apps.get_model('tasks', 'Task').objects.using(alias)
    actions = apps.get_model('smk', 'SmkCorrectiveAction').objects.using(alias)
    designs = apps.get_model('smk', 'SmkActionDesign').objects.using(alias)
    links = list(tasks.filter(source_type='SMK_DESIGN').select_related(
        'smk_design__finding', 'smk_design__result', 'status',
    ).order_by('smk_source_id', 'smk_design__finding__display_order', 'pk'))
    uses = Counter(task.smk_design.finding_id for task in links)
    if designs.count() != len(links):
        unlinked = list(designs.filter(task__isnull=True).values_list('pk', flat=True))
        raise RuntimeError(f'Cannot reverse SMK designs without tasks: {unlinked}')
    next_positions = {}
    for task in links:
        design = task.smk_design
        if uses[design.finding_id] != 1 or actions.filter(
            non_conformity_id=design.finding_id, superseded_at__isnull=True,
        ).exclude(pk=design.result_id).exists():
            raise RuntimeError(
                f'Cannot reverse SMK design task {task.pk}, finding {design.finding_id}: '
                'multiple assignments or manual measures for the same finding'
            )
        if (task.status.code == 'COMPLETED') != (design.result_id is not None):
            raise RuntimeError(f'Cannot reverse SMK design task {task.pk}: incompatible status and result')
        if (
            design.finding.source_id != task.smk_source_id or design.finding.superseded_at
            or task.status.code not in {'IN_PROGRESS', 'COMPLETED', 'CANCELLED'}
        ):
            raise RuntimeError(f'Cannot reverse SMK design task {task.pk}: incompatible finding or status')
        if design.result_id and (
            not task.execution_comment.strip()
            or _compatible_results(actions, task, design.finding_id) != [(design.result_id, design.result.display_order)]
        ):
            raise RuntimeError(f'Cannot reverse SMK design task {task.pk}: result {design.result_id} cannot be restored')
        restored_position = (
            design.result.display_order if design.result_id
            else _append_position(next_positions, actions, task.smk_source_id)
        )
        if restored_position != design.display_order:
            raise RuntimeError(
                f'Cannot reverse SMK design task {task.pk}, finding {design.finding_id}: '
                f'display order {design.display_order} would become {restored_position}'
            )
    for task in links:
        tasks.filter(pk=task.pk).update(smk_design_finding_id=task.smk_design.finding_id, smk_design_id=None)
    designs.all().delete()
    _check_pending_foreign_keys(schema_editor)


class Migration(migrations.Migration):
    dependencies = [
        ('smk', '0013_smk_action_design'),
        ('tasks', '0023_smk_design_task'),
    ]

    operations = [
        migrations.AddField(
            model_name='task', name='smk_design',
            field=models.OneToOneField(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name='task', to='smk.smkactiondesign', verbose_name='Поручение на разработку КМ',
            ),
        ),
        migrations.RemoveConstraint(model_name='task', name='task_smk_design_finding_matches_type'),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField(model_name='task', name='smk_design_finding'),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(
                condition=(Q(source_type='SMK_DESIGN', smk_design__isnull=False)
                           | (~Q(source_type='SMK_DESIGN') & Q(smk_design__isnull=True))),
                name='task_smk_design_matches_type',
            ),
        ),
    ]
