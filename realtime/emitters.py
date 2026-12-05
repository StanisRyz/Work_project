"""The API business services call.

Each function is the single place where one business fact becomes one event:
it builds the payload from a factory, resolves the audience from the existing
routing rules and registers publication for after the commit.

Every emitter returns early when real-time is disabled — *before* resolving
recipients — so the default configuration performs no extra queries.

These are called explicitly from services, never from `post_save` signals, so
loading a fixture, a technical `save()` or a half-built object graph can never
produce an event.
"""

from .factories import (
    act_created_event,
    act_status_changed_event,
    act_updated_event,
    board_updated_event,
    comment_created_event,
    notification_created_event,
    notification_read_event,
    protocol_approval_changed_event,
    protocol_created_event,
    protocol_deleted_event,
    protocol_status_changed_event,
    protocol_updated_event,
    task_completed_event,
    task_created_event,
    task_updated_event,
    workup_created_event,
    workup_deleted_event,
    workup_updated_event,
)
from .targets import user_targets
from .publisher import publish_after_commit, realtime_enabled
from .recipients import (
    act_created_targets,
    act_status_changed_targets,
    act_targets,
    board_targets,
    comment_targets,
    notification_read_targets,
    notification_targets,
    protocol_targets,
    task_targets,
    workup_targets,
)


def emit_notification_created(notification):
    """One created Notification row → at most one event.

    Call sites must only pass genuinely created rows: a deduplicated
    `get_or_create` hit must not reach this function.
    """
    if not realtime_enabled():
        return None
    event = notification_created_event(notification)
    publish_after_commit(event, notification_targets(notification))
    return event


def emit_notification_read(user, notification_ids, unread_count, scope):
    """One aggregated event per user per read operation.

    Nothing is emitted when no row actually changed, so a repeated click on an
    already-read notification stays silent.
    """
    if not realtime_enabled():
        return None
    notification_ids = list(notification_ids)
    if not notification_ids:
        return None
    event = notification_read_event(
        user_id=getattr(user, 'pk', user),
        notification_ids=notification_ids,
        unread_count=unread_count,
        scope=scope,
    )
    publish_after_commit(event, notification_read_targets(user))
    return event


def emit_task_created(task, assignee_ids):
    """Call only after the task *and* all its assignees are saved."""
    if not realtime_enabled():
        return None
    event = task_created_event(task, assignee_ids)
    publish_after_commit(event, task_targets(task))
    return event


def emit_task_updated(task, changed_fields=(), *, affected_user_ids=()):
    """Call after a significant change to an already-saved task.

    Currently emitted by `tasks.services.replace_task_assignees`. A future
    task-editing service must use this too, instead of inventing its own event.
    """
    if not realtime_enabled():
        return None
    event = task_updated_event(task, changed_fields)
    publish_after_commit(event, [*task_targets(task), *user_targets(affected_user_ids)])
    return event


def emit_task_completed(task):
    if not realtime_enabled():
        return None
    event = task_completed_event(task)
    publish_after_commit(event, task_targets(task))
    return event


def emit_act_created(act):
    """Call only after the act and its defects are saved, inside the atomic
    block, so a rollback or a failed validation publishes nothing."""
    if not realtime_enabled():
        return None
    event = act_created_event(act)
    publish_after_commit(event, act_created_targets(act))
    return event


def emit_act_updated(act, *, affected_user_ids=()):
    if not realtime_enabled():
        return None
    event = act_updated_event(act)
    publish_after_commit(event, [*act_targets(act), *user_targets(affected_user_ids)])
    return event


def emit_act_status_changed(act, history_event):
    """One event per successful transition, built on the locked act instance."""
    if not realtime_enabled():
        return None
    event = act_status_changed_event(act, history_event)
    publish_after_commit(event, act_status_changed_targets(act, history_event))
    return event


def emit_protocol_created(protocol):
    """Call inside the atomic block, after the protocol and its author row exist."""
    if not realtime_enabled():
        return None
    event = protocol_created_event(protocol)
    publish_after_commit(event, protocol_targets(protocol))
    return event


def emit_protocol_updated(protocol):
    """Call only when a save actually changed the stored document.

    A submission that stored nothing new produces no `EDITED` history event,
    and it must not produce an event here either.
    """
    if not realtime_enabled():
        return None
    event = protocol_updated_event(protocol)
    publish_after_commit(event, protocol_targets(protocol))
    return event


def emit_protocol_deleted(protocol_id):
    """Call with the primary key of a draft that was actually removed.

    The row is already gone by then, so the audience cannot be derived from it
    — and it does not need to be: every reader could see the protocol, and
    every reader has to learn it disappeared from the registry.
    """
    if not realtime_enabled():
        return None
    event = protocol_deleted_event(protocol_id)
    publish_after_commit(event, protocol_targets())
    return event


def emit_protocol_status_changed(protocol, from_status):
    """One event per observable transition, built on the locked protocol.

    Called once at the end of a transition, not at each internal step: a
    submission that archives itself in the same transaction never passed
    through a state any user could observe, so it is one event.
    """
    if not realtime_enabled():
        return None
    event = protocol_status_changed_event(protocol, from_status)
    publish_after_commit(event, protocol_targets(protocol))
    return event


def emit_protocol_approval_changed(protocol, approval):
    """Call after an approval row was persisted with its decision."""
    if not realtime_enabled():
        return None
    event = protocol_approval_changed_event(protocol, approval)
    publish_after_commit(event, protocol_targets(protocol))
    return event


def emit_comment_created(comment):
    if not realtime_enabled():
        return None
    event = comment_created_event(comment)
    publish_after_commit(event, comment_targets(comment))
    return event


def emit_workup_created(entry):
    """Call only for a genuinely new «Проработка» row.

    A repeated calculation that `get_or_create` resolves to the row already in
    the journal changed nothing, so it must not reach this function.
    """
    if not realtime_enabled():
        return None
    event = workup_created_event(entry)
    publish_after_commit(event, workup_targets())
    return event


def emit_workup_updated(entry, change):
    """Call after a persisted change to a saved row, on the locked instance."""
    if not realtime_enabled():
        return None
    event = workup_updated_event(entry, change)
    publish_after_commit(event, workup_targets())
    return event


def emit_workup_deleted(entry_id):
    """Call with the primary key of a row that was actually removed."""
    if not realtime_enabled():
        return None
    event = workup_deleted_event(entry_id)
    publish_after_commit(event, workup_targets())
    return event


def emit_board_updated(board_id, change, card_id=None):
    """One successful board write → one event, published after the commit.

    Called by `boards/services.py` only, inside the write's own `atomic()`
    block and only once something was really stored: a refusal raises before
    it and a rollback discards the publication, and a write that changed
    nothing does not reach it.
    """
    if not realtime_enabled():
        return None
    event = board_updated_event(board_id, change, card_id)
    publish_after_commit(event, board_targets(board_id))
    return event
