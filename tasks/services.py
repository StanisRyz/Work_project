import logging
import time
from functools import partial

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ecosystem.logging_utils import log_event
from realtime.emitters import emit_task_completed, emit_task_created, emit_task_updated
from references.models import TaskStatus

from .models import Task, TaskAssignee, TaskReopening
from .permissions import (
    can_complete_task,
    can_delete_task_attachment,
    can_reopen_task,
    can_upload_task_attachment,
)


logger = logging.getLogger('ecosystem.workflow')
attachment_logger = logging.getLogger('ecosystem.attachments')


class TaskWorkflowError(Exception):
    pass


def _pk_of(value):
    return getattr(value, 'pk', value if isinstance(value, int) else None)


def replace_task_assignees(task, users, *, actor=None, notify_removed=False):
    """Set a saved task's assignees to exactly `users`, atomically.

    The single place assignments may change. There is no UI for editing a
    task's assignees yet, so this exists as the safe extension point rather
    than as a feature: any future editing screen must call this instead of
    touching `TaskAssignee` directly, and no signal is involved.

    Bumping `Task.updated_at` is the whole point. Assignments live in a child
    table, so writing them leaves the task row — and therefore the real-time
    tasks revision derived from it — untouched unless the parent is saved
    explicitly. `actor` is accepted for symmetry with the other services and
    for future history/audit use; it is not a permission check.
    """
    target_ids = sorted({user.pk if hasattr(user, 'pk') else int(user) for user in users})
    if not target_ids:
        log_event(
            logger,
            'INFO',
            'task.operation_rejected',
            operation='replace_assignees',
            task_id=_pk_of(task),
            actor_user_id=_pk_of(actor),
            reason='no_assignees',
            outcome='rejected',
        )
        raise TaskWorkflowError('У задачи должен остаться хотя бы один исполнитель.')

    started = time.monotonic()
    with transaction.atomic():
        task = task.__class__.objects.select_for_update().get(pk=task.pk)
        if task.source_type == Task.SourceType.SMK_DESIGN and target_ids != [task.individual_assignee_id]:
            raise TaskWorkflowError('Назначенного автора мероприятия нельзя заменить.')
        current_ids = set(
            TaskAssignee.objects.filter(task=task).values_list('user_id', flat=True)
        )
        removed = current_ids - set(target_ids)
        added = [user_id for user_id in target_ids if user_id not in current_ids]
        if not removed and not added:
            return task

        if removed:
            TaskAssignee.objects.filter(task=task, user_id__in=removed).delete()
        TaskAssignee.objects.bulk_create(
            [TaskAssignee(task=task, user_id=user_id) for user_id in added]
        )
        # Explicit, never a signal: `updated_at` is `auto_now=True`, which
        # Django only applies to fields listed in `update_fields`.
        task.save(update_fields=['updated_at'])
        emit_task_updated(task, changed_fields=('assignees',), affected_user_ids=removed if notify_removed else ())
    # Counts only: who was added or removed is in the task's own records, and
    # a log file is not the place for a list of employees.
    log_event(
        logger,
        'INFO',
        'task.assignees_replaced',
        task_id=task.pk,
        act_id=task.act_id,
        actor_user_id=_pk_of(actor),
        assignee_count=len(target_ids),
        added_count=len(added),
        removed_count=len(removed),
        duration_ms=(time.monotonic() - started) * 1000,
        outcome='ok',
    )
    return task


def complete_task(task, user, execution_comment):
    """Complete one shared task once, on behalf of one assigned employee."""
    started = time.monotonic()

    def _rejected(reason, previous_status=None):
        # A second completion, a lost race or a missing right — an ordinary
        # outcome, recorded by reason code. The execution comment is the
        # employee's own text and is never logged.
        log_event(
            logger,
            'INFO',
            'task.operation_rejected',
            operation='complete',
            task_id=_pk_of(task),
            act_id=getattr(task, 'act_id', None),
            actor_user_id=_pk_of(user),
            previous_status=previous_status,
            reason=reason,
            duration_ms=(time.monotonic() - started) * 1000,
            outcome='rejected',
        )

    with transaction.atomic():
        task = task.__class__.objects.select_for_update().prefetch_related('assignees').get(pk=task.pk)
        previous_status = getattr(task.status, 'code', None)
        # Stated separately from the permission check so the refusal is
        # legible in the log: this is not "you may not", it is "this kind of
        # task is not finished this way". `can_complete_task` refuses it too.
        if task.is_routing_task:
            reason = (
                'protocol_approval_not_completable'
                if task.source_type == Task.SourceType.PROTOCOL_APPROVAL
                else 'act_workflow_not_completable'
            )
            _rejected(reason, previous_status)
            raise TaskWorkflowError(
                'Задача согласования протокола не завершается таким образом.'
                if task.source_type == Task.SourceType.PROTOCOL_APPROVAL
                else 'Этап обработки акта закрывается действием в самом акте.'
            )
        if task.source_type == Task.SourceType.SMK_DESIGN:
            _rejected('smk_design_requires_measure', previous_status)
            raise TaskWorkflowError('Укажите мероприятие, срок и ответственных в форме разработки КМ.')
        if not can_complete_task(task, user):
            _rejected('not_permitted_or_already_completed', previous_status)
            raise TaskWorkflowError('Завершение задачи недоступно.')
        execution_comment = (execution_comment or '').strip()
        if not execution_comment:
            _rejected('empty_execution_comment', previous_status)
            raise TaskWorkflowError('Укажите результат выполнения задачи.')
        # The attachment requirement, checked here and nowhere else: the page
        # only announces it, and the button is never hidden or disabled for it.
        # `requires_attachment` is this task's own snapshot, so a later edit of
        # the protocol decision or corrective action behind it changes nothing;
        # and the attachments are this task's own, so a split исполнитель
        # cannot be carried by a colleague's separate task. Who uploaded the
        # file, how many there are and what kind they are is deliberately not
        # asked — one attachment existing is the whole rule.
        if task.requires_attachment and not task.attachments.exists():
            _rejected('missing_required_attachment', previous_status)
            raise TaskWorkflowError('Для выполнения этой задачи необходимо добавить вложение.')
        try:
            completed_status = TaskStatus.objects.get(code='COMPLETED', is_active=True)
        except TaskStatus.DoesNotExist as exc:
            log_event(
                logger,
                'ERROR',
                'task.operation_failed',
                operation='complete',
                task_id=_pk_of(task),
                act_id=getattr(task, 'act_id', None),
                actor_user_id=_pk_of(user),
                previous_status=previous_status,
                error_type='MissingCompletedTaskStatus',
                outcome='failed',
            )
            raise TaskWorkflowError('Не найден активный статус задачи «Выполнено».') from exc
        mark_task_completed(task, user, execution_comment, completed_status)
    log_event(
        logger,
        'INFO',
        'task.completed',
        task_id=task.pk,
        act_id=task.act_id,
        actor_user_id=_pk_of(user),
        assignee_count=len(task.assignees.all()),
        previous_status=previous_status,
        next_status=completed_status.code,
        duration_ms=(time.monotonic() - started) * 1000,
        outcome='ok',
    )
    return task


def mark_task_completed(task, user, execution_comment, completed_status):
    """Persist a completion after its owning workflow validates and locks it."""
    task.status = completed_status
    task.completed_by = user
    task.completed_at = timezone.now()
    task.execution_comment = execution_comment
    task.save(
        update_fields=['status', 'completed_by', 'completed_at', 'execution_comment', 'updated_at']
    )
    emit_task_completed(task)


REOPEN_REASON_REQUIRED = 'Укажите причину возврата задачи в работу.'


def reopen_task(task, user, reason):
    """Put one wrongly closed task back into work, keeping everything it holds.

    The counterpart of `complete_task()` and deliberately its narrow mirror: it
    withdraws the *claim* that the work was finished — `completed_by` and
    `completed_at`, which are no longer true — and touches nothing else. The
    attachments are not read here at all, and `execution_comment` is kept on
    purpose: it is what was written about this task, the исполнитель corrects
    it rather than retyping it, and the next completion overwrites it anyway.

    `can_reopen_task()` is the whole rule about who and what, asked here under
    the row lock and not only in the view: a task completed, cancelled or
    reopened in another tab since the page was rendered must not still accept
    the request.

    `reason` is required: a non-whitespace sentence saying why the result was
    not accepted, checked after the permission under the same lock. It is
    stored as one `TaskReopening` row in the same transaction, together with
    the completion it withdraws (who, when, the result written then), because
    `completed_by`/`completed_at` are cleared on the task itself — the row is
    what keeps that history.

    Its исполнители — not the one returning it — are told
    (`notify_task_reopened()`, `TASK_REOPENED`, bell and mail); the reason
    itself is read on the task («История возвратов»).
    """
    reason = (reason or '').strip()
    started = time.monotonic()
    with transaction.atomic():
        if (
            task.source_type == Task.SourceType.SMK and task.smk_action.non_conformity_id
            and hasattr(task.smk_action.non_conformity, 'design_task')
        ):
            from smk.models import SmkSource

            source = SmkSource.objects.select_for_update().get(pk=task.smk_source_id)
            if source.is_archived:
                raise TaskWorkflowError('Задача по архивной записи СМК недоступна для возврата.')
        task = (
            Task.objects.select_for_update()
            .select_related('status')
            .get(pk=task.pk)
        )
        previous_status = task.status.code
        if not can_reopen_task(task, user):
            log_event(
                logger,
                'INFO',
                'task.operation_rejected',
                operation='reopen',
                task_id=task.pk,
                act_id=task.act_id,
                actor_user_id=_pk_of(user),
                previous_status=previous_status,
                reason='not_permitted_or_not_completed',
                outcome='rejected',
            )
            raise TaskWorkflowError('Возврат задачи в работу недоступен.')
        if not reason:
            log_event(
                logger,
                'INFO',
                'task.operation_rejected',
                operation='reopen',
                task_id=task.pk,
                act_id=task.act_id,
                actor_user_id=_pk_of(user),
                previous_status=previous_status,
                reason='missing_reopen_reason',
                outcome='rejected',
            )
            raise TaskWorkflowError(REOPEN_REASON_REQUIRED)
        reopening = TaskReopening.objects.create(
            task=task,
            reason=reason,
            reopened_by=user,
            previous_completed_by_id=task.completed_by_id,
            previous_completed_at=task.completed_at,
            previous_execution_comment=task.execution_comment,
        )
        task.status = _active_status('IN_PROGRESS', 'В работе')
        task.completed_by = None
        task.completed_at = None
        # `auto_now` is only applied to fields named in `update_fields`, so
        # `updated_at` — and the real-time revision token derived from it — is
        # listed explicitly, exactly as `complete_task()` lists it.
        task.save(
            update_fields=['status', 'completed_by', 'completed_at', 'updated_at']
        )
        # Inside the lock, like every other status change here. Not
        # `emit_task_completed()`: the task is now open, and announcing it as
        # completed is precisely the claim this call withdraws.
        emit_task_updated(task, changed_fields=('status',))
        # In the same transaction, after the row it describes exists: a
        # refused or rolled-back return tells nobody.
        from notifications.services import notify_task_reopened

        notify_task_reopened(
            task, user, [assignee.user for assignee in task.assignees.select_related('user')], reopening,
        )
    log_event(
        logger,
        'INFO',
        'task.reopened',
        task_id=task.pk,
        act_id=task.act_id,
        source_type=task.source_type,
        actor_user_id=_pk_of(user),
        previous_status=previous_status,
        next_status=task.status.code,
        duration_ms=(time.monotonic() - started) * 1000,
        outcome='ok',
    )
    return task


# --------------------------------------------------------------------------
# Protocol workflow task lifecycle
#
# Protocol tasks are written *only* through these four functions, called only
# from `protocols/services.py` inside the workflow transaction that already
# holds the `Protocol` row lock. They are deliberately not transactional on
# their own: a protocol transition that fails halfway must take every task it
# created with it, so the caller's `atomic()` block is the unit of work.
#
# `complete_task()` stays untouched and keeps refusing `PROTOCOL_APPROVAL`:
# an approval task is closed by the protocol decision, never by an employee
# posting an execution result.
# --------------------------------------------------------------------------


def _active_status(code, label):
    try:
        return TaskStatus.objects.get(code=code, is_active=True)
    except TaskStatus.DoesNotExist as exc:
        log_event(
            logger,
            'ERROR',
            'task.operation_failed',
            operation='resolve_status',
            status_code=code,
            error_type='MissingTaskStatus',
            outcome='failed',
        )
        raise TaskWorkflowError(f'Не найден активный статус задачи «{label}».') from exc


def _save_new_task(task, assignee_ids, *, actor):
    """Validate the source shape, save, attach assignees, announce once."""
    if not assignee_ids:
        raise TaskWorkflowError('У задачи должен быть хотя бы один исполнитель.')
    try:
        # Restates the check constraint in readable form, and adds the
        # cross-table `protocol_action.protocol == protocol` rule SQL cannot.
        task.clean()
    except ValidationError as exc:
        raise TaskWorkflowError('Некорректный источник задачи.') from exc
    task.save()
    TaskAssignee.objects.bulk_create(
        [TaskAssignee(task=task, user_id=user_id) for user_id in assignee_ids]
    )
    # Only once the assignees exist, so the event never describes a half-built
    # task; `publish_after_commit` keeps a rolled-back transaction silent.
    emit_task_created(task, assignee_ids)
    log_event(
        logger,
        'INFO',
        'task.created',
        task_id=task.pk,
        act_id=task.act_id,
        protocol_id=task.protocol_id,
        source_type=task.source_type,
        workflow_stage=task.workflow_stage or None,
        actor_user_id=_pk_of(actor),
        assignee_count=len(assignee_ids),
        next_status=task.status.code,
        outcome='ok',
    )
    return task


def create_act_action_task(action, assignee_ids, *, created_by, individual_assignee_id=None):
    """The real task an act corrective action becomes once the act is approved.

    Two shapes of the same call, exactly as `create_protocol_action_task()` has:
    without `individual_assignee_id` this is the shared task the corrective
    action has always produced, carrying every assignee; with one it is a task
    split off for that single person, and then the assignee list must be
    exactly them — a split task whose `TaskAssignee` rows disagreed with the
    name on the task would be completable by someone the task does not
    represent.

    The act, the root analysis, the wording, the department and the deadline
    are read from the corrective action itself, so a caller cannot pair a task
    with the wrong act; `Task.clean()` inside `_save_new_task()` then re-checks
    that whole chain and that the individual really is an assignee of it. The
    two uniqueness rules are the constraints on `Task`, not a check here.

    This owns the task, not the decision to make one: how many to create, and
    whether the act may be approved at all, stay in `acts/services.py`.
    """
    unique_ids = sorted(set(assignee_ids))
    if individual_assignee_id is not None and unique_ids != [individual_assignee_id]:
        raise TaskWorkflowError(
            'Персональная задача по акту создаётся ровно на одного исполнителя.'
        )
    task = Task(
        # Stated, not inferred: the source type is what the task registry, the
        # completion guard and the source constraint read.
        source_type=Task.SourceType.ACT,
        act=action.root_analysis.act,
        root_analysis=action.root_analysis,
        source_action=action,
        individual_assignee_id=individual_assignee_id,
        task_text=action.comment,
        department=action.department,
        due_date=action.due_date,
        # A snapshot, taken now and never read back: the corrective action stays
        # editable until this task exists, and a completed task must keep saying
        # what was required of it. A split action gives every one of its tasks
        # the same requirement, so each исполнитель satisfies it on their own
        # task; a shared one is satisfied by any single attachment on it.
        requires_attachment=action.requires_attachment,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, unique_ids, actor=created_by)


def create_protocol_approval_task(protocol, approver, *, department, due_date, created_by, task_text):
    """One `PROTOCOL_APPROVAL` task: one protocol, one approver, no action."""
    task = Task(
        source_type=Task.SourceType.PROTOCOL_APPROVAL,
        protocol=protocol,
        task_text=task_text,
        department=department,
        due_date=due_date,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, [approver.pk], actor=created_by)


def create_protocol_action_task(
    protocol, action, assignee_ids, *, created_by, individual_assignee_id=None
):
    """The real task a protocol decision becomes once the protocol archives.

    Two shapes of the same call. Without `individual_assignee_id` this is the
    shared task the decision has always produced, carrying every assignee.
    With one it is a task split off for that single person, and then the
    assignee list must be exactly them: a split task whose `TaskAssignee` rows
    disagreed with the name on the task would be completable by someone the
    task does not represent.

    Neither uniqueness rule is re-checked here — the two constraints on `Task`
    are the guarantee that a decision has at most one shared task and at most
    one task per assignee, and that the individual really is an assignee of the
    decision is `Task.clean()`'s cross-table rule inside `_save_new_task()`.
    """
    unique_ids = sorted(set(assignee_ids))
    if individual_assignee_id is not None and unique_ids != [individual_assignee_id]:
        raise TaskWorkflowError(
            'Персональная задача протокола создаётся ровно на одного исполнителя.'
        )
    task = Task(
        source_type=Task.SourceType.PROTOCOL_ACTION,
        protocol=protocol,
        protocol_action=action,
        individual_assignee_id=individual_assignee_id,
        task_text=action.task_text,
        department=action.department,
        due_date=action.due_date,
        # A snapshot, exactly as `create_act_action_task()` takes one: the
        # decision stays editable until this task exists, and both execution
        # modes carry the same requirement — one shared task satisfied by any
        # single attachment, or one per assignee each satisfied on its own.
        # `PROTOCOL_APPROVAL` never gets it: an approval is not executed here.
        requires_attachment=action.requires_attachment,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, unique_ids, actor=created_by)


# --------------------------------------------------------------------------
# СМК workflow task lifecycle
#
# Written *only* through `create_smk_action_task()` and `cancel_smk_action_tasks()`,
# called only from `smk/services.py` inside the transaction that stores or
# corrects the record. Not transactional on their own, for the same reason the
# protocol functions above are not: a record that fails halfway must take every
# task it created with it — and a correction that fails must give the cancelled
# ones back.
# --------------------------------------------------------------------------


def create_smk_design_task(finding, author, *, due_date, created_by):
    task = Task(
        source_type=Task.SourceType.SMK_DESIGN,
        smk_source=finding.source,
        smk_design_finding=finding,
        individual_assignee=author,
        department=author.userprofile.department,
        task_text='Разработайте корректирующее мероприятие по несоответствию:\n' + finding.text,
        due_date=due_date,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, [author.pk], actor=created_by)


def create_smk_action_task(
    source, action, assignee_ids, *, created_by, individual_assignee_id=None
):
    """The real task an СМК корректирующее мероприятие becomes.

    The same two shapes `create_act_action_task()` and
    `create_protocol_action_task()` have. Without `individual_assignee_id` this
    is the shared task the measure produces, carrying every исполнитель; with
    one it is a task split off for that single person, and then the assignee
    list must be exactly them — a split task whose `TaskAssignee` rows
    disagreed with the name on the task would be completable by someone the
    task does not represent.

    The wording, the department and the deadline are read from the measure
    itself, so a caller cannot pair a task with the wrong record;
    `Task.clean()` inside `_save_new_task()` then re-checks that the measure
    really belongs to the record it was given and that the individual really is
    one of its исполнители.

    «At most one shared task per measure, and at most one per исполнитель» is
    the pair of constraints on `Task`, not a check here.
    """
    unique_ids = sorted(set(assignee_ids))
    if individual_assignee_id is not None and unique_ids != [individual_assignee_id]:
        raise TaskWorkflowError(
            'Персональная задача СМК создаётся ровно на одного исполнителя.'
        )
    task = Task(
        source_type=Task.SourceType.SMK,
        smk_source=source,
        smk_action=action,
        individual_assignee_id=individual_assignee_id,
        task_text=action.task_text,
        department=action.department,
        due_date=action.due_date,
        # Always, for an СМК task alone: the measure no longer carries an
        # answer, because выполнение по СМК is proven with a file. Still a
        # snapshot rather than a rule read at completion time — a task issued
        # while the requirement was the author's own choice keeps saying what
        # was really asked of it, and `complete_task()` remains the only place
        # it is enforced.
        requires_attachment=True,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, unique_ids, actor=created_by)


def create_bug_report_task(report, assignee_ids, *, created_by, due_date):
    """The real task a «Сообщить об ошибке» report becomes.

    One shape only: a bug is one piece of work, shared by everybody flagged
    «Ответственный за ошибки», so whoever fixes it closes it for the rest.
    There is no `individual_assignee` argument — splitting a single bug between
    five people would ask five of them to fix it once each — and no
    `department`, because the assignees are chosen by a flag rather than by a
    unit and may sit in any number of them.

    The wording is the report's own message, read from the report itself so a
    caller cannot pair a task with the wrong text; the deadline is passed in,
    because how long a bug may wait is `bugs/services.py`'s policy and not this
    module's. «One task per report» is `unique_bug_report_task`, not a check
    here.
    """
    task = Task(
        source_type=Task.SourceType.BUG,
        bug_report=report,
        task_text=report.message,
        due_date=due_date,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, sorted(set(assignee_ids)), actor=created_by)


# --------------------------------------------------------------------------
# Board card tasks
#
# Written *only* through these two functions, called only from
# `boards/services.py` inside the transaction that already holds the board and
# card locks. Assignees change through `replace_task_assignees()`, like every
# other task's. Completion is the ordinary `complete_task()`, and the card's
# «Готово» is derived from it (`boards.columns`), so nothing here knows about
# columns.
# --------------------------------------------------------------------------


def create_board_card_task(card, assignee_ids, *, created_by, due_date, task_text, department=None):
    """The one task a board card is the work of.

    Shared, never split: a card is one piece of work, and whoever finishes it
    finishes it for the rest. The wording is composed by
    `boards.services.compose_task_text()` and the department — none for a new
    card, a board being shared work of several departments — is passed in, so
    this module owns the task and not the board's rules.
    «One task per card» is `unique_board_card_task`, not a check here.
    """
    task = Task(
        source_type=Task.SourceType.BOARD,
        board_card=card,
        task_text=task_text,
        department=department,
        due_date=due_date,
        requires_attachment=False,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, sorted(set(assignee_ids)), actor=created_by)


def update_board_card_task(task, *, task_text, due_date, actor):
    """Rewrite a live board task's wording and deadline, under its row lock.

    Only a `BOARD` task still `IN_PROGRESS`: a completed one is a record of
    work done, and a cancelled one was withdrawn. A call that changes nothing
    writes nothing and emits nothing.
    """
    started = time.monotonic()

    def _rejected(reason):
        log_event(
            logger,
            'INFO',
            'task.operation_rejected',
            operation='update_board_card_task',
            task_id=_pk_of(task),
            actor_user_id=_pk_of(actor),
            reason=reason,
            outcome='rejected',
        )

    task_text = (task_text or '').strip()
    if not task_text:
        _rejected('empty_task_text')
        raise TaskWorkflowError('Текст задачи не может быть пустым.')
    if due_date is None:
        _rejected('missing_due_date')
        raise TaskWorkflowError('Укажите срок задачи.')
    with transaction.atomic():
        task = Task.objects.select_for_update().get(pk=task.pk)
        if task.source_type != Task.SourceType.BOARD:
            _rejected('not_board_task')
            raise TaskWorkflowError('Задача не относится к доске.')
        if task.status.code != 'IN_PROGRESS':
            _rejected('not_in_progress')
            raise TaskWorkflowError('Изменить можно только задачу в работе.')
        changed = []
        if task.task_text != task_text:
            task.task_text = task_text
            changed.append('task_text')
        if task.due_date != due_date:
            task.due_date = due_date
            changed.append('due_date')
        if not changed:
            return task
        # `updated_at` listed explicitly: `auto_now` is applied only to the
        # fields named in `update_fields`.
        task.save(update_fields=[*changed, 'updated_at'])
        emit_task_updated(task, changed_fields=tuple(changed))
    log_event(
        logger,
        'INFO',
        'task.updated',
        task_id=task.pk,
        source_type=task.source_type,
        actor_user_id=_pk_of(actor),
        changed_fields=','.join(changed),
        duration_ms=(time.monotonic() - started) * 1000,
        outcome='ok',
    )
    return task


def cancel_board_card_task(task, *, actor, reason):
    """Withdraw one board card's work, without pretending it was done.

    The board's own counterpart of `cancel_smk_action_tasks()`, called only by
    `boards.services.cancel_card()` inside its transaction, under the task's row
    lock. Only a `BOARD` task still `IN_PROGRESS`: a completed one really
    happened, and a cancelled one is already withdrawn. The reason is required
    — it is what a person reads on the card instead of a result.
    `completed_by` and `execution_comment` are left exactly as they are, and
    nobody is notified: the task simply leaves «Мои задачи».
    """
    reason = (reason or '').strip()

    def _rejected(why):
        log_event(
            logger,
            'INFO',
            'task.operation_rejected',
            operation='cancel_board_card_task',
            task_id=_pk_of(task),
            actor_user_id=_pk_of(actor),
            reason=why,
            outcome='rejected',
        )

    if not reason:
        _rejected('empty_reason')
        raise TaskWorkflowError('Укажите причину отмены.')
    with transaction.atomic():
        task = Task.objects.select_for_update().get(pk=task.pk)
        if task.source_type != Task.SourceType.BOARD:
            _rejected('not_board_task')
            raise TaskWorkflowError('Задача не относится к доске.')
        if task.status.code != 'IN_PROGRESS':
            _rejected('not_in_progress')
            raise TaskWorkflowError('Отменить можно только задачу в работе.')
        previous_status = task.status.code
        cancelled_status = _active_status('CANCELLED', 'Отменена')
        task.status = cancelled_status
        task.cancelled_at = timezone.now()
        task.cancelled_by = actor
        task.cancellation_reason = reason
        # `updated_at` listed explicitly, as in `cancel_smk_action_tasks()`:
        # the real-time revision tokens are derived from it.
        task.save(
            update_fields=[
                'status', 'cancelled_at', 'cancelled_by', 'cancellation_reason',
                'updated_at',
            ]
        )
        emit_task_updated(task, changed_fields=('status',))
    log_event(
        logger,
        'INFO',
        'task.cancelled',
        task_id=task.pk,
        source_type=task.source_type,
        actor_user_id=_pk_of(actor),
        previous_status=previous_status,
        next_status=cancelled_status.code,
        outcome='ok',
    )
    return task


def cancel_smk_action_tasks(actions, *, actor, reason):
    """Close the live tasks of the given СМК мероприятия, without completing one.

    Called by `smk.services.update_smk_source()` for exactly the measures a
    correction changed or removed — never for the whole record: a measure that
    came back unchanged keeps the task its исполнитель already holds. The rows
    stay — nothing is deleted — and `reason` is the sentence a person reads on
    the task page.

    Tasks in a final status are left exactly as they are: a completed task is a
    thing that really happened, and cancelling it would rewrite that. So is a
    task already cancelled by an earlier correction.

    Returns the tasks it closed, so the caller can name them in the record's
    history.
    """
    action_ids = [action.pk for action in actions]
    if not action_ids:
        return []
    cancelled_status = _active_status('CANCELLED', 'Отменена')
    cancelled_at = timezone.now()
    closed = []
    tasks = (
        Task.objects.select_for_update()
        .filter(source_type=Task.SourceType.SMK, smk_action_id__in=action_ids)
        .exclude(status__is_final=True)
        .order_by('pk')
    )
    for task in tasks:
        previous_status = task.status.code
        task.status = cancelled_status
        task.cancelled_at = cancelled_at
        task.cancelled_by = actor
        task.cancellation_reason = reason
        # `auto_now` is only applied to fields named in `update_fields`, so
        # `updated_at` — and the real-time revision token derived from it — is
        # listed explicitly, exactly as `complete_task()` lists it.
        task.save(
            update_fields=[
                'status', 'cancelled_at', 'cancelled_by', 'cancellation_reason',
                'updated_at',
            ]
        )
        emit_task_updated(task, changed_fields=('status',))
        log_event(
            logger,
            'INFO',
            'task.cancelled',
            task_id=task.pk,
            source_type=task.source_type,
            smk_source_id=task.smk_source_id,
            actor_user_id=_pk_of(actor),
            previous_status=previous_status,
            next_status=cancelled_status.code,
            outcome='ok',
        )
        closed.append(task)
    return closed


def _close_approval_task(task, *, approver, decided_at, reason):
    if task is None:
        return None
    if task.source_type != Task.SourceType.PROTOCOL_APPROVAL:
        raise TaskWorkflowError('Так закрывается только задача согласования протокола.')
    task.status = _active_status('COMPLETED', 'Выполнено')
    task.completed_by = approver
    task.completed_at = decided_at
    # `auto_now` fields are only bumped when named in `update_fields`.
    task.save(update_fields=['status', 'completed_by', 'completed_at', 'updated_at'])
    emit_task_completed(task)
    log_event(
        logger,
        'INFO',
        'task.protocol_approval_closed',
        task_id=task.pk,
        protocol_id=task.protocol_id,
        actor_user_id=_pk_of(approver),
        reason=reason,
        next_status='COMPLETED',
        outcome='ok',
    )
    return task


def complete_protocol_approval_task(task, approver, decided_at):
    """Close an approval task because that person approved.

    No execution comment: the decision itself is the result, and it is recorded
    on the `ProtocolApproval` row, not in the task's free text.
    """
    return _close_approval_task(task, approver=approver, decided_at=decided_at, reason='approved')


def cancel_protocol_approval_task(task, decided_at):
    """Close an approval task that is no longer needed, claiming nothing.

    Used when the protocol goes back for revision: the remaining approvers no
    longer have anything to sign, so `completed_by` stays NULL rather than
    naming someone who never decided.
    """
    return _close_approval_task(task, approver=None, decided_at=decided_at, reason='cancelled')


# --------------------------------------------------------------------------
# Documentation task lifecycle
#
# Written only through the functions below, called only from
# `documents/services.py` inside the transaction that stores the version, the
# decision or the acknowledgement. Every document task is personal — one
# version, one person, `individual_assignee` naming them — so the uniqueness
# constraints on `Task` are what make a repeated request harmless.
#
# `DOCUMENT_ACK` and `DOCUMENT_APPROVAL` are routing entries, closed by what
# the person does on the document page («Ознакомлен», «Согласовать»,
# «Вернуть»); `DOCUMENT_REVIEW` is ordinary work, completed through
# `complete_task()` with the usual execution comment.
# --------------------------------------------------------------------------


DOCUMENT_TASK_SOURCES = frozenset({
    Task.SourceType.DOCUMENT_ACK,
    Task.SourceType.DOCUMENT_APPROVAL,
    Task.SourceType.DOCUMENT_REVIEW,
})


def create_document_task(source_type, version, assignee, *, created_by, due_date, task_text, department=None):
    """One personal task about one document version."""
    if source_type not in DOCUMENT_TASK_SOURCES:
        raise TaskWorkflowError('Неизвестный тип задачи по документу.')
    task = Task(
        source_type=source_type,
        document_version=version,
        individual_assignee=assignee,
        task_text=task_text,
        department=department,
        due_date=due_date,
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, [assignee.pk], actor=created_by)


def complete_document_routing_task(task, *, user, closed_at):
    """Close an acknowledgement or approval entry because its answer was given.

    The answer itself — «Ознакомлен», «Согласовано» — is recorded by
    `documents/services.py` on the document side; this only takes the entry off
    the person's queue, naming them, exactly as
    `complete_protocol_approval_task()` does. Already-final tasks are left
    alone, so a repeated click changes nothing.
    """
    if task is None or task.status.is_final:
        return None
    if task.source_type not in {Task.SourceType.DOCUMENT_ACK, Task.SourceType.DOCUMENT_APPROVAL}:
        raise TaskWorkflowError('Так закрывается только задача ознакомления или согласования документа.')
    task.status = _active_status('COMPLETED', 'Выполнено')
    task.completed_by = user
    task.completed_at = closed_at
    task.save(update_fields=['status', 'completed_by', 'completed_at', 'updated_at'])
    emit_task_completed(task)
    log_event(
        logger,
        'INFO',
        'task.document_task_completed',
        task_id=task.pk,
        source_type=task.source_type,
        actor_user_id=_pk_of(user),
        next_status='COMPLETED',
        outcome='ok',
    )
    return task


def cancel_document_tasks(tasks, *, actor, reason):
    """Withdraw open document tasks nobody needs to finish any more.

    The rest of an approval round after a return, the acknowledgements of a
    version replaced before they were read, everything open on a document sent
    to «Корзина» or cancelled. Nobody is named as having done the work —
    `completed_by` stays empty, as it does for every cancelled task — and tasks
    already final are left exactly as they are. Returns the tasks it closed.
    """
    cancelled_status = _active_status('CANCELLED', 'Отменена')
    cancelled_at = timezone.now()
    closed = []
    for task in tasks:
        if task.status.is_final or task.source_type not in DOCUMENT_TASK_SOURCES:
            continue
        task.status = cancelled_status
        task.cancelled_at = cancelled_at
        task.cancelled_by = actor
        task.cancellation_reason = reason
        task.save(update_fields=['status', 'cancelled_at', 'cancelled_by', 'cancellation_reason', 'updated_at'])
        emit_task_updated(task, changed_fields=('status',))
        log_event(
            logger,
            'INFO',
            'task.cancelled',
            task_id=task.pk,
            source_type=task.source_type,
            actor_user_id=_pk_of(actor),
            next_status=cancelled_status.code,
            outcome='ok',
        )
        closed.append(task)
    return closed


# --------------------------------------------------------------------------
# Act workflow task lifecycle
#
# The act's route made visible in «Задачи». One active routing task per act at
# a time, naming the stage the act is waiting on and assigned to every active
# holder of the role that has to act. Written *only* through these functions,
# called only from `acts/services.py` inside the transaction that already holds
# the act row lock — which is also what makes "at most one active task per act"
# true without a database constraint: two transitions of one act cannot run at
# the same time.
#
# These tasks are never completed by an employee. `complete_task()` and
# `can_complete_task()` both refuse them, exactly as they refuse a protocol
# approval task: the real action is «внести решение КО», «выполнить анализ ТО»
# or «утвердить акт», and it is taken on the act.
# --------------------------------------------------------------------------


# What the person is being asked to do, per stage. One sentence, no act number:
# the task's source link leads to the act itself.
WORKFLOW_STAGE_TEXT = {
    Task.WorkflowStage.KO_REVIEW: 'Рассмотреть акт и внести решения по дефектам.',
    Task.WorkflowStage.TO_ANALYSIS: 'Выполнить анализ по акту.',
    Task.WorkflowStage.OTK_REVIEW: 'Проверить акт и утвердить его или вернуть на анализ.',
    Task.WorkflowStage.OTK_REWORK: 'Доработать акт после возврата и передать его на решение.',
}


def _workflow_task_department(assignees):
    """The department to show on a routing task, or `None`.

    A stage belongs to a *role*, not to one department, so there is nothing
    authoritative to store: the first assignee who has a department lends its
    name to the row, and an installation where nobody has one simply shows no
    department. Never a reason to refuse an act transition.
    """
    for user in assignees:
        profile = getattr(user, 'userprofile', None)
        department = getattr(profile, 'department', None) if profile is not None else None
        if department is not None:
            return department
    return None


def close_act_workflow_tasks(act, *, closed_at=None, reason='stage_finished'):
    """Close every active routing task of this act. Returns how many.

    Called before opening the next stage's task and on approval, when there is
    no next stage. `completed_by` stays NULL on purpose: nobody "performed" a
    queue entry — the act moved, and the entry stopped being relevant.
    """
    closed_at = closed_at or timezone.now()
    tasks = list(
        Task.objects.select_for_update()
        .filter(act=act, source_type=Task.SourceType.ACT_WORKFLOW)
        .exclude(status__code='COMPLETED')
    )
    if not tasks:
        return 0
    completed = _active_status('COMPLETED', 'Выполнено')
    for task in tasks:
        task.status = completed
        task.completed_at = closed_at
        # `auto_now` fields are only bumped when named in `update_fields`.
        task.save(update_fields=['status', 'completed_at', 'updated_at'])
        emit_task_completed(task)
        log_event(
            logger,
            'INFO',
            'task.act_workflow_closed',
            task_id=task.pk,
            act_id=task.act_id,
            workflow_stage=task.workflow_stage,
            reason=reason,
            next_status='COMPLETED',
            outcome='ok',
        )
    return len(tasks)


def create_act_workflow_task(act, stage, assignees, *, created_by, due_date=None):
    """One shared routing task for the stage this act is now waiting on.

    `assignees` is every active holder of the role that has to act. An empty
    list creates nothing and is *not* an error: a plant with no active КО
    employee must still be able to send an act to КО, exactly as it already
    receives no notification. The act's own deadline is the task's deadline —
    the stage is what has to happen before it.
    """
    assignees = [user for user in assignees if user is not None]
    if not assignees:
        log_event(
            logger,
            'INFO',
            'task.act_workflow_skipped',
            act_id=_pk_of(act),
            workflow_stage=stage,
            reason='no_active_assignees',
            outcome='skipped',
        )
        return None
    task = Task(
        source_type=Task.SourceType.ACT_WORKFLOW,
        act=act,
        workflow_stage=stage,
        task_text=(
            'Внести решения по дефектам и выполнить анализ по ранее начатому маршруту.'
            if stage == Task.WorkflowStage.TO_ANALYSIS and _combined_to_act(act)
            else WORKFLOW_STAGE_TEXT[stage]
        ),
        department=_workflow_task_department(assignees),
        due_date=due_date or act.due_date or timezone.localdate(),
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    return _save_new_task(task, sorted({user.pk for user in assignees}), actor=created_by)


# Which open routing entries a role lent by a substitution joins. `OTK_REWORK`
# is not here: it belongs to the act's author, not to ОТК at large.
SUBSTITUTABLE_WORKFLOW_STAGES = {
    'otk': (Task.WorkflowStage.OTK_REVIEW,),
    'ko': (Task.WorkflowStage.KO_REVIEW,),
    'ko_mp': (Task.WorkflowStage.KO_REVIEW,),
    'ko_tr': (Task.WorkflowStage.KO_REVIEW,),
    'ko_pir': (Task.WorkflowStage.KO_REVIEW,),
    'to': (Task.WorkflowStage.TO_ANALYSIS, Task.WorkflowStage.KO_REVIEW),
    'to_mp': (Task.WorkflowStage.TO_ANALYSIS,),
    'to_rl': (Task.WorkflowStage.TO_ANALYSIS, Task.WorkflowStage.KO_REVIEW),
    'to_tr': (Task.WorkflowStage.TO_ANALYSIS,),
}


@transaction.atomic
def add_substitute_to_open_act_workflow_tasks(user, role, *, actor=None):
    """Put a substitute on the act-stage entries their lent role already has.

    A routing task is assigned when the act enters a stage, to whoever holds
    the role *then*; a substitution that starts while acts are already waiting
    would otherwise leave those entries out of the substitute's «Мои задачи»
    even though they may act on the acts themselves. Only open `ACT_WORKFLOW`
    entries of the matching stage, and only by adding — nobody is taken off.
    Personal work (corrective actions, protocol and СМК tasks) is never moved:
    a substitution lends a role, not somebody's tasks. Returns how many tasks
    gained the user.
    """
    from acts.routing import load_routing

    if load_routing(shared=True) is not None:
        return 0
    stages = SUBSTITUTABLE_WORKFLOW_STAGES.get(role, ())
    if not stages:
        return 0
    tasks = (
        Task.objects.filter(
            source_type=Task.SourceType.ACT_WORKFLOW,
            workflow_stage__in=stages,
            status__code='IN_PROGRESS',
        )
        .exclude(assignees__user=user)
        .order_by('pk')
    )
    from acts.permissions import ko_roles_for_act, to_roles_for_act

    added = 0
    for task in tasks.select_related('act'):
        if (
            task.workflow_stage == Task.WorkflowStage.KO_REVIEW
            and role not in ko_roles_for_act(task.act)
        ):
            # A workshop КО joins only the acts that have defects of their цех.
            continue
        if task.workflow_stage == Task.WorkflowStage.TO_ANALYSIS and role not in to_roles_for_act(task.act):
            continue
        current = list(TaskAssignee.objects.filter(task=task).values_list('user_id', flat=True))
        replace_task_assignees(task, [*current, user.pk], actor=actor)
        added += 1
    if added:
        log_event(
            logger,
            'INFO',
            'task.substitute_added',
            user_id=user.pk,
            role=role,
            task_count=added,
            actor_user_id=_pk_of(actor),
            outcome='ok',
        )
    return added


def _combined_to_act(act):
    from acts.workshops import uses_combined_to

    return uses_combined_to(act)


def move_act_workflow_task(act, stage, assignees, *, created_by, reason='stage_changed'):
    """Close the act's current routing task and open the next one, in order.

    The single entry point `acts/services.py` uses for every transition, so the
    queue can never show two stages of one act at once, nor keep showing a
    stage the act has left. `stage=None` closes without opening anything —
    approval, where the act's route ends.
    """
    close_act_workflow_tasks(act, reason=reason)
    if stage is None:
        return None
    return create_act_workflow_task(act, stage, assignees, created_by=created_by)


def active_users_for_roles(roles):
    """Active holders of any of `roles`, each once, in a stable order."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    from accounts.roles import role_holders_q

    condition = Q(pk__in=[])
    for role in roles:
        condition |= role_holders_q(role)
    return list(
        get_user_model()
        .objects.select_related('userprofile__department')
        .filter(is_active=True, userprofile__is_active=True)
        .filter(condition)
        .distinct()
        .order_by('pk')
    )


def active_users_for_role(role):
    """Active users whose active profile carries `role`.

    The same rule `notifications.services` routes act events by — an inactive
    account or an inactive profile holds no role — expressed once here so the
    task queue and the notification cannot address different people.
    """
    from django.contrib.auth import get_user_model

    from accounts.roles import role_holders_q

    # The profile's own role or one lent by a substitution in force today.
    return list(
        get_user_model()
        .objects.select_related('userprofile__department')
        .filter(is_active=True, userprofile__is_active=True)
        .filter(role_holders_q(role))
        .distinct()
        .order_by('pk')
    )


# --------------------------------------------------------------------------
# The ПДО rejection task
#
# When КО prohibits the use of defective «Цех МП» products, someone has to
# plan replacements. That is real, executable work — an ordinary task ПДО
# finishes with an execution comment — and deliberately not an `ACT` task: it
# comes from the КО decision, months before the ТО analysis exists, so there
# is no corrective action to hang it on.
#
# Recipients are resolved by *organisational department*, not by role: the
# people who plan production are the employees of Department `PDO`, whatever
# role each of them holds. A Руководитель working there is included; a ПДО-role
# user filed under another department is not.
# --------------------------------------------------------------------------


# The department that plans replacement products. A code, not a name: names are
# editable in Admin, the code is the identifier the seed migration writes.
PDO_DEPARTMENT_CODE = 'PDO'

# One rejected defect, one line — the task page renders the text with
# `linebreaksbr`, so the sentences stay separate facts.
LINE_SEPARATOR = '\n'


def _rejection_value(value, fallback='—'):
    """A printable value for a field that legacy data may have left blank.

    The «Цех МП» profile requires all of these, so on current data the fallback
    never shows. It exists because an act stored years ago must not be able to
    abort a КО transition over an empty string.
    """
    text = str(value).strip() if value not in (None, '') else ''
    return text or fallback


def describe_rejected_defect(act, defect):
    """One sentence about one prohibited «Цех МП» defect.

    «<номенклатура> забраковано <N> шт. по заказу №<заказ>, ЗНП №<ЗНП>,
    Партия №<партия>.» — the wording the plant uses. Quantities are never
    added together across defects: two ЗНП rows are two facts, and a synthetic
    total would describe a batch that does not exist.
    """
    return (
        f'{_rejection_value(act.nomenclature)} забраковано '
        f'{_rejection_value(defect.nonconforming_quantity, "—")} шт. '
        f'по заказу №{_rejection_value(act.order_number)}, '
        f'ЗНП №{_rejection_value(defect.znp_number)}, '
        f'Партия №{_rejection_value(defect.party_number)}.'
    )


def get_pdo_recipients():
    """Active employees of the active Department `PDO`, ordered by pk.

    By department, not by role — planning replacement products is what that
    department does, and its members' roles are irrelevant. An absent or
    deactivated department yields nobody, which the caller treats as "skip",
    never as a failure.
    """
    from django.contrib.auth import get_user_model

    return list(
        get_user_model()
        .objects.select_related('userprofile__department')
        .filter(
            is_active=True,
            userprofile__is_active=True,
            userprofile__department__is_active=True,
            userprofile__department__code=PDO_DEPARTMENT_CODE,
        )
        .order_by('pk')
    )


def ensure_act_rejection_task(act, defects, *, created_by):
    """The one ПДО rejection task for this act, created at most once.

    `defects` is every already-saved defect of the act whose КО decision
    prohibits use and whose workshop is «Цех МП», in the act's own order. An
    empty list creates nothing. One task for the whole act — one sentence per
    defect, one line each — because ПДО plans a replacement for the act, not
    a separate errand per ЗНП row.

    Idempotent on two levels: the existence check below covers the ordinary
    repeat, and `unique_act_rejection_task` covers the race the check cannot
    see. Called from inside the КО transition's `atomic()` block under the act
    row lock, so it rolls back with the transition — and an
    `IntegrityError` from anything *other* than that unique index is left to
    propagate rather than swallowed.
    """
    if not defects:
        return None
    if Task.objects.filter(act=act, source_type=Task.SourceType.ACT_REJECTION).exists():
        log_event(
            logger,
            'INFO',
            'task.act_rejection_skipped',
            act_id=_pk_of(act),
            reason='already_exists',
            outcome='skipped',
        )
        return None

    recipients = get_pdo_recipients()
    if not recipients:
        # Never a reason to refuse the КО decision: the act still has to move
        # to ТО, and a plant with no ПДО account simply gets no task.
        log_event(
            logger,
            'INFO',
            'task.act_rejection_skipped',
            act_id=_pk_of(act),
            reason='no_pdo_recipients',
            outcome='skipped',
        )
        return None

    department = recipients[0].userprofile.department
    task = Task(
        source_type=Task.SourceType.ACT_REJECTION,
        act=act,
        task_text=LINE_SEPARATOR.join(
            describe_rejected_defect(act, defect) for defect in defects
        ),
        department=department,
        # The act's own review deadline. Legacy rows may have none, and a
        # missing deadline must not abort the transition either.
        due_date=act.due_date or timezone.localdate(),
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    task = _save_new_task(task, [user.pk for user in recipients], actor=created_by)
    # Only after the task and its assignees exist, and only on the one call
    # that really created it — the early returns above are what keeps a
    # repeated or concurrent КО transition from notifying ПДО twice.
    from notifications.services import notify_act_rejection_task_assigned

    notify_act_rejection_task_assigned(task, created_by, recipients)
    return task


# The wording the plant uses for the paper copy of a decided act. The act's
# number is not repeated in it: «Источник» names and links the act.
ACT_PRINT_TASK_TEXT = 'Распечатать акт и передать контроллерам ОТК'
# The paper goes to the controllers the next working day at the latest.
ACT_PRINT_DUE_WORKING_DAYS = 1


def act_print_recipient_roles(act):
    """Who prints the decided act: ОТК, and the мастера of the act's цеха.

    The мастер of each цех the act has defects in — «Цех МП» → «Мастер МП и
    РЛ», «Цех ПиР» → «Мастер ПиР», «Цех ТР» → «Мастер ТР» — plus the retired
    «Мастер производства», who still stands for every цех, exactly as the
    retired general КО still decides every defect. A defect with no workshop,
    or an act with no defects, is every цех's. Routing only: none of these
    roles gains a right from being told.
    """
    from accounts.models import UserProfile
    from acts import workshops

    masters = {
        workshops.MP_SHOP: UserProfile.Role.MAS_MP_RL,
        workshops.RL_SHOP: UserProfile.Role.MAS_MP_RL,
        workshops.PIR_SHOP: UserProfile.Role.MAS_PIR,
        workshops.TR_SHOP: UserProfile.Role.MAS_TR,
    }
    roles = {UserProfile.Role.OTK, UserProfile.Role.MAS}
    defect_workshops = [defect.workshop for defect in act.defects.all()]
    if not defect_workshops or any(workshop not in masters for workshop in defect_workshops):
        roles |= set(masters.values())
    else:
        roles |= {masters[workshop] for workshop in defect_workshops}
    return frozenset(roles)


def ensure_act_print_task(act, *, created_by):
    """«Распечатать акт и передать контроллерам ОТК» once КО has decided.

    Called by `acts/services.apply_ko_decision()` inside the transition's
    `atomic()` block, under the act row lock, on the call that moves the act
    from `KO_REVIEW` to `TO_ANALYSIS` — every defect decided. One shared task
    for the act: every active holder of a role `act_print_recipient_roles()`
    names — ОТК and the мастера of the act's цеха — is an исполнитель
    (`active_users_for_roles()`, lent roles included), and whoever prints the
    act closes it for the rest.

    At most one *open* print task per act. A decision taken again after ТО
    returned the act to КО asks for a fresh copy only when the previous one was
    already printed; while it is still open, the same task stands — the act it
    names is the current one. The act row lock is what makes that check
    sufficient: two КО transitions of one act cannot run at once, exactly as
    for the act's routing entry. Nobody holding any of those roles skips the
    task and logs it — it never blocks the КО decision.
    """
    from ecosystem.workdays import add_working_days

    if Task.objects.filter(
        act=act, source_type=Task.SourceType.ACT_PRINT, status__code='IN_PROGRESS',
    ).exists():
        log_event(
            logger,
            'INFO',
            'task.act_print_skipped',
            act_id=_pk_of(act),
            reason='already_open',
            outcome='skipped',
        )
        return None
    recipients = active_users_for_roles(act_print_recipient_roles(act))
    if not recipients:
        log_event(
            logger,
            'INFO',
            'task.act_print_skipped',
            act_id=_pk_of(act),
            reason='no_recipients',
            outcome='skipped',
        )
        return None
    task = Task(
        source_type=Task.SourceType.ACT_PRINT,
        act=act,
        task_text=ACT_PRINT_TASK_TEXT,
        due_date=add_working_days(timezone.localdate(), ACT_PRINT_DUE_WORKING_DAYS),
        created_by=created_by,
        status=_active_status('IN_PROGRESS', 'В работе'),
    )
    task = _save_new_task(task, [user.pk for user in recipients], actor=created_by)
    from notifications.services import notify_act_print_task_assigned

    notify_act_print_task_assigned(task, created_by, recipients)
    return task


# --------------------------------------------------------------------------
# Task attachments
#
# Optional files on an ordinary, executable task. Upload is its own request,
# never part of completion, so a task is still finished with its execution
# comment and no file at all. The one upload policy in
# `ecosystem.attachments` decides what may be stored; `tasks.permissions`
# decides who may store or remove it; this decides nothing and only writes.
#
# Deletion exists for the ordinary mistake — the wrong file was picked — and is
# bounded by the same permission: while the task is still `IN_PROGRESS`, its
# assignees and an administrator may take a file off it. A completed or
# cancelled task keeps everything attached to it.
# --------------------------------------------------------------------------


def add_task_attachment(task, user, uploaded_file):
    """Attach one file to an ordinary task, atomically.

    Storage is not transactional with the database, so the file is written
    first and removed again if the row cannot be saved — the act attachment
    service does exactly this, and an orphaned file is worse than a failed
    upload. The permission is re-checked under the task's row lock, because a
    task completed meanwhile no longer accepts uploads.
    """
    from .models import TaskAttachment

    if not can_upload_task_attachment(task, user):
        log_event(
            attachment_logger,
            'WARNING',
            'attachment.access_denied',
            task_id=_pk_of(task),
            user_id=_pk_of(user),
            operation='upload',
            outcome='denied',
        )
        raise TaskWorkflowError('Добавление вложения к задаче недоступно.')

    attachment = TaskAttachment(
        task=task,
        uploaded_by=user if getattr(user, 'is_authenticated', False) else None,
        original_name=uploaded_file.name,
        file_size=getattr(uploaded_file, 'size', 0) or 0,
        content_type=getattr(uploaded_file, 'content_type', '') or '',
    )
    file_written = False
    try:
        attachment.file.save(uploaded_file.name, uploaded_file, save=False)
        file_written = True
        with transaction.atomic():
            locked = (
                Task.objects.select_for_update()
                .select_related('status')
                .prefetch_related('assignees')
                .get(pk=task.pk)
            )
            if not can_upload_task_attachment(locked, user):
                raise TaskWorkflowError('Добавление вложения к задаче недоступно.')
            attachment.task = locked
            attachment.save()
    except Exception:
        if file_written:
            _delete_task_attachment_file(
                attachment.file.storage,
                attachment.file.name,
                task_id=_pk_of(task),
                user_id=_pk_of(user),
                operation='upload_rollback',
                failure_outcome='orphan_cleanup_failed',
            )
        raise

    # Identifiers and a size only — never the file's name or its path.
    log_event(
        attachment_logger,
        'INFO',
        'attachment.uploaded',
        attachment_id=attachment.pk,
        task_id=_pk_of(task),
        user_id=_pk_of(user),
        size_bytes=attachment.file_size,
        operation='upload',
        outcome='ok',
    )
    return attachment


def _delete_task_attachment_file(
    storage, file_name, *, task_id, attachment_id=None, user_id=None,
    operation, failure_outcome,
):
    """Best-effort removal of one stored file.

    Storage is not transactional, so it is driven from both ends of an
    attachment's life: a rollback after the row could not be written, and a
    deletion once the row is gone. Passing the storage and the name rather than
    the model instance is what lets the second case run on commit, when the
    row no longer exists.
    """
    if not file_name:
        return
    try:
        storage.delete(file_name)
    except Exception as exc:  # noqa: BLE001 - storage cleanup is best-effort
        log_event(
            attachment_logger,
            'WARNING',
            'attachment.storage_failed',
            attachment_id=attachment_id,
            task_id=task_id,
            user_id=user_id,
            operation=operation,
            error_type=type(exc).__name__,
            outcome=failure_outcome,
        )


def delete_task_attachment(attachment, user):
    """Remove one file from an ordinary task, atomically.

    The mirror of `add_task_attachment()`, and it re-asks the same question
    under the task's row lock: a task completed or cancelled between the page
    render and this request no longer accepts the change, which is what keeps a
    closed task's attachment history intact. The database row goes first and
    the file is unlinked only after the transaction commits, so a rolled-back
    delete can never leave a row pointing at a file that is gone.

    Returns `True` when a row was removed and `False` when it had already
    disappeared — deleting the same attachment twice is not an error.
    """
    from .models import TaskAttachment

    if not can_delete_task_attachment(attachment, user):
        log_event(
            attachment_logger,
            'WARNING',
            'attachment.access_denied',
            attachment_id=_pk_of(attachment),
            task_id=getattr(attachment, 'task_id', None),
            user_id=_pk_of(user),
            operation='delete',
            outcome='denied',
        )
        raise TaskWorkflowError('Удаление вложения задачи недоступно.')

    task_id = attachment.task_id
    attachment_id = attachment.pk
    with transaction.atomic():
        # Fixed lock order, the same one the act service uses: the task first,
        # then its attachment.
        locked_task = (
            Task.objects.select_for_update()
            .select_related('status')
            .prefetch_related('assignees')
            .filter(pk=task_id)
            .first()
        )
        if locked_task is None:
            return False
        locked_attachment = (
            TaskAttachment.objects.select_for_update()
            .filter(pk=attachment_id, task_id=task_id)
            .first()
        )
        if locked_attachment is None:
            return False
        locked_attachment.task = locked_task
        if not can_delete_task_attachment(locked_attachment, user):
            raise TaskWorkflowError('Удаление вложения задачи недоступно.')

        file_name = locked_attachment.file.name
        storage = locked_attachment.file.storage
        locked_attachment.delete()
        transaction.on_commit(
            partial(
                _delete_task_attachment_file,
                storage,
                file_name,
                attachment_id=attachment_id,
                task_id=task_id,
                user_id=_pk_of(user),
                operation='delete_file',
                failure_outcome='orphaned_file',
            )
        )

    # Identifiers only — never the file's name or its path.
    log_event(
        attachment_logger,
        'INFO',
        'attachment.deleted',
        attachment_id=attachment_id,
        task_id=task_id,
        user_id=_pk_of(user),
        operation='delete',
        outcome='ok',
    )
    return True
