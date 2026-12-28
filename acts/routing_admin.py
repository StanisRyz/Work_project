"""Save the global roster and align the existing open act-stage tasks."""

import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import UserProfile
from ecosystem.logging_utils import log_event
from realtime.emitters import emit_act_updated

from . import routing
from .models import Act, ActWorkflowResponsibility, ActWorkflowRouting
from .permissions import is_act_admin, lab_journal_profiles


def can_configure_act_routing(user):
    return is_act_admin(user) and user.is_active


def eligible_profiles(scope=None):
    if scope == routing.Scope.JOURNAL_LAB:
        return lab_journal_profiles().select_related('user')
    return UserProfile.objects.filter(is_active=True, user__is_active=True).select_related('user')


def ensure_profile_can_leave(*, profile_id=None, user_id=None):
    """Keep selected employees active until an administrator replaces them."""
    settings = routing.routing_settings(exclusive=True)
    if not settings or not settings.enabled:
        return
    owners = ActWorkflowResponsibility.objects.all()
    owners = owners.filter(profile_id=profile_id) if profile_id else owners.filter(profile__user_id=user_id)
    if owners.exists():
        raise ValidationError(
            'Сотрудник назначен ответственным за проработку актов. '
            'Сначала измените назначения в настройке проработки.'
        )


@transaction.atomic
def save_act_routing(*, actor, enabled, revision, selected):
    if not can_configure_act_routing(actor):
        raise PermissionDenied
    ActWorkflowRouting.objects.get_or_create(pk=1)
    settings = routing.routing_settings(exclusive=True)
    if settings.revision != revision:
        raise ValidationError('Настройка уже изменилась. Откройте её заново.')
    if settings.enabled and not enabled:
        raise ValidationError('После запуска именных назначений укажите новых ответственных вместо отключения режима.')

    selected = {scope: set(selected.get(scope, ())) for scope in routing.Scope.values}
    profile_ids = set().union(*selected.values())
    profiles = {profile.pk: profile for profile in eligible_profiles().filter(pk__in=profile_ids)}
    if profiles.keys() != profile_ids:
        raise ValidationError('Одного из сотрудников отключили. Выберите активных сотрудников.')
    journal = selected[routing.Scope.JOURNAL_LAB]
    if journal and lab_journal_profiles().filter(pk__in=journal).count() != len(journal):
        raise ValidationError('Для журнала Лаборатории выберите сотрудников с доступом к её актам.')
    before = set(ActWorkflowResponsibility.objects.values_list('scope', 'profile_id'))
    # Both lists may stay empty until the workshop starts. Once active,
    # keep both mandatory, including when a draft is still with ОТК.
    active = {scope for scope, _ in before} if settings.enabled else set()
    unused = {routing.Scope.JOURNAL_LAB}
    for pair in routing.OPTIONAL_ROUTES.values():
        if not active.intersection(pair) and not any(selected[scope] for scope in pair):
            unused.update(pair)
    missing = [scope.label for scope in routing.Scope if scope not in unused and not selected[scope]]
    if enabled and missing:
        raise ValidationError('Назначьте ответственных во всех областях. Остались ' + ', '.join(missing) + '.')

    after = {(scope, pk) for scope, ids in selected.items() for pk in ids}
    if before == after and settings.enabled == enabled:
        return settings, ''

    removed = before - after
    added = after - before
    for scope in routing.Scope.values:
        retiring = [pk for key, pk in removed if key == scope]
        if retiring:
            ActWorkflowResponsibility.objects.filter(scope=scope, profile_id__in=retiring).delete()
    ActWorkflowResponsibility.objects.bulk_create([
        ActWorkflowResponsibility(scope=scope, profile_id=pk) for scope, pk in sorted(added)
    ])
    settings.enabled = enabled
    settings.revision += 1
    settings.save(update_fields=['enabled', 'revision', 'updated_at'])

    updated = 0
    if enabled:
        updated = _sync_open_acts(
            routing.NamedActRouting({
                scope: {profiles[pk].user_id for pk in ids} for scope, ids in selected.items()
            }), settings.revision, actor,
        )

    log_event(
        logging.getLogger('ecosystem.workflow'), 'INFO', 'act.routing_changed',
        actor_user_id=actor.pk, revision=settings.revision, enabled=enabled,
        added_count=len(added), removed_count=len(removed), changed_task_count=updated,
        outcome='ok',
    )
    changes = []
    if not added and not removed:
        changes.append('Списки ответственных сохранены.')
    for scope in routing.Scope:
        old_ids = sorted(pk for key, pk in before if key == scope)
        new_ids = sorted(pk for key, pk in after if key == scope)
        if old_ids != new_ids:
            changes.append(f'{scope.label} · профили {old_ids} → {new_ids}.')
    status = 'включён' if enabled else 'подготовка'
    message = f'Ревизия {settings.revision}, режим {status}, число обновлённых задач {updated}. '
    return settings, message + ' '.join(changes)


def _sync_open_acts(policy, revision, actor):
    from notifications.services import notify_act_stage_reassigned
    from tasks.models import Task
    from tasks.services import create_act_workflow_task, replace_task_assignees

    pending = (
        Q(status__code__in=routing.STAGE_BY_STATUS)
        | (Q(status__code='CREATED_OTK') & routing.returned_otk_q())
    )
    acts = (
        Act.objects.filter(pending).select_related('status').prefetch_related('defects')
        .select_for_update(of=('self',)).order_by('pk')
    )
    stray = Task.objects.filter(
        source_type=Task.SourceType.ACT_WORKFLOW, status__code='IN_PROGRESS',
    ).exclude(act_id__in=Act.objects.filter(pending).values('pk')).select_related('act').first()
    if stray:
        raise ValidationError(f'У акта {stray.act.number} есть открытая задача вне текущего маршрута.')
    count = 0
    for act in acts:
        route_error = routing.missing_route_message(act, policy)
        if route_error:
            raise ValidationError(f'Акт {act.number}. {route_error}')
        stage = routing.current_stage(act)
        expected = policy.user_ids(act, stage)
        if not expected:
            raise ValidationError(f'У акта {act.number} нет ответственного на текущем этапе.')
        open_tasks = list(Task.objects.filter(
            act=act, source_type=Task.SourceType.ACT_WORKFLOW, status__code='IN_PROGRESS',
        ))
        task = open_tasks[0] if open_tasks else None
        if len(open_tasks) > 1 or (task and task.workflow_stage != stage):
            raise ValidationError(f'У акта {act.number} открытые задачи не совпадают с текущим этапом.')
        previous = set(task.assignees.values_list('user_id', flat=True)) if task else set()
        if previous == expected:
            continue
        users = list(policy.users(act, stage))
        if task:
            task = replace_task_assignees(task, users, actor=actor, notify_removed=True)
        else:
            task = create_act_workflow_task(act, stage, users, created_by=actor)
        notify_act_stage_reassigned(
            act, task, actor, [user for user in users if user.pk not in previous], revision,
        )
        act.updated_at = timezone.now()
        act.save(update_fields=['updated_at'])
        emit_act_updated(act, affected_user_ids=previous | expected)
        count += 1
    return count
