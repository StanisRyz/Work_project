from dataclasses import dataclass
from urllib.parse import urljoin

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import UserProfile
from realtime.emitters import emit_notification_created, emit_notification_read

from .models import Notification, NotificationDelivery


@dataclass(frozen=True)
class NotificationText:
    title: str
    message: str
    required_action: str


HISTORY_EVENT_TYPES = {
    'SENT_TO_KO': Notification.EventType.ACT_SENT_TO_KO,
    'SENT_TO_TO': Notification.EventType.ACT_SENT_TO_TO,
    'TO_ANALYSIS_APPLIED': Notification.EventType.ACT_SENT_TO_OTK,
    'RETURNED_TO_OTK': Notification.EventType.ACT_RETURNED_TO_OTK,
    'RETURNED_TO_KO': Notification.EventType.ACT_RETURNED_TO_KO,
    'RETURNED_TO_TO': Notification.EventType.ACT_RETURNED_TO_TO,
    'APPROVED': Notification.EventType.ACT_APPROVED,
}

# How many unread notifications the bell menu ever shows.
HEADER_NOTIFICATION_LIMIT = 5

# Every source relation is LEFT JOINed: selecting one is harmless for a
# notification that has none, and listing all three is what keeps a mixed page
# of act, protocol and task notifications free of per-row queries. The protocol
# type comes along because a protocol notification's label is built from it.
NOTIFICATION_SOURCE_SELECT_RELATED = (
    'actor',
    'related_act',
    'related_protocol__protocol_type',
    'related_task__protocol__protocol_type',
    'related_task__smk_source',
    'related_bug_report',
    'related_document',
    'related_task__document_version__document',
    'related_board_request__board',
)

# Where each source type lives on the row, which route opens it, and how the
# «открыть» link is captioned. One table, so a new source type is one entry
# rather than a conditional in the model, the services and two templates.
SOURCE_FIELDS = {
    Notification.SourceType.ACT: 'related_act',
    Notification.SourceType.PROTOCOL: 'related_protocol',
    Notification.SourceType.TASK: 'related_task',
    Notification.SourceType.BUG: 'related_bug_report',
    Notification.SourceType.DOCUMENT: 'related_document',
    Notification.SourceType.REQUEST: 'related_board_request',
}

SOURCE_ROUTES = {
    Notification.SourceType.ACT: ('acts:detail', 'Открыть акт'),
    Notification.SourceType.PROTOCOL: ('protocols:detail', 'Открыть протокол'),
    Notification.SourceType.TASK: ('tasks:detail', 'Открыть задачу'),
    Notification.SourceType.BUG: ('bugs:detail', 'Открыть сообщение об ошибке'),
    Notification.SourceType.DOCUMENT: ('documents:document_detail', 'Открыть документ'),
    # The request's own page: its author may not read the board, so the link
    # never leads to the board or to the card's task.
    Notification.SourceType.REQUEST: ('boards:request_detail', 'Открыть заявку'),
}

# Which events also leave the application by email. The list is deliberately
# a list of *business facts a person has to act on or wants to know about* —
# not of every notification. `COMMENT_ADDED` is the one act event kept out on
# purpose: comments are frequent, they carry no required action of their own,
# and mailing each one turns the mailbox into noise nobody reads.
#
# Routing tasks (`ACT_WORKFLOW`, `PROTOCOL_APPROVAL`) appear nowhere here
# because they produce no notification at all — their domain event already
# tells the same person the same thing, and a second mail for the queue entry
# would be a duplicate.
EMAIL_ELIGIBLE_EVENTS = {
    Notification.EventType.ACT_SENT_TO_KO,
    Notification.EventType.ACT_SENT_TO_TO,
    Notification.EventType.ACT_SENT_TO_OTK,
    Notification.EventType.ACT_RETURNED_TO_OTK,
    Notification.EventType.ACT_RETURNED_TO_KO,
    Notification.EventType.ACT_RETURNED_TO_TO,
    Notification.EventType.ACTION_ASSIGNED,
    Notification.EventType.ACT_APPROVED,
    Notification.EventType.PROTOCOL_APPROVAL_REQUIRED,
    Notification.EventType.PROTOCOL_RETURNED_FOR_REVISION,
    Notification.EventType.PROTOCOL_APPROVED,
    Notification.EventType.PROTOCOL_TASK_ASSIGNED,
    Notification.EventType.ACT_REJECTION_ASSIGNED,
    # «Распечатать акт и передать контроллерам ОТК» after the КО decision: an
    # assignment like the ПДО one, and the paper copy is what the controllers
    # on the shop floor wait for.
    Notification.EventType.ACT_PRINT_ASSIGNED,
    # A completed task returned to work: the result was not accepted and the
    # исполнитель has to do it again — work given back, like an assignment.
    Notification.EventType.TASK_REOPENED,
    Notification.EventType.SMK_TASK_ASSIGNED,
    # A board card put on somebody: work they did not choose themselves. A
    # cancelled card, a completed one and a new message in a card's
    # «Обсуждение» stay in the bell only: nothing is asked of anybody, and a
    # lively card would flood the mailbox. A subtask put on somebody is the
    # same fact; «все подзадачи выполнены» (`BOARD_SUBTASKS_DONE`) is a
    # question to people already on the card, and stays in the bell.
    Notification.EventType.BOARD_TASK_ASSIGNED,
    # Somebody named with «@» in a card's «Чат»: a colleague asking this person
    # in particular to look — a request, like an assignment, and often to
    # somebody who is not watching the board. An ordinary message, a completed
    # card a follower hears of, stays in the bell.
    Notification.EventType.BOARD_CARD_MENTION,
    # A board card's срок coming tomorrow, and its срок passed: the work on
    # somebody's desk is due — the same duty an assignment is, and often for
    # somebody who has not opened the board today. A срок moved
    # (`BOARD_DUE_CHANGED`) is information for people already on the card and
    # stays in the bell.
    Notification.EventType.BOARD_DUE_SOON,
    Notification.EventType.BOARD_OVERDUE,
    # A card that waited for another («ждёт СНБ-14») may now be started: its
    # исполнители were held up by somebody else's work and are told the
    # moment it is over — often from another board they do not watch. And a
    # card entering a column somebody asked to hear about («🔔 Сообщать о
    # новых карточках»): the master of a shop following «Запуск в работу»
    # asked for exactly this, and is not necessarily on the board today.
    Notification.EventType.BOARD_UNBLOCKED,
    Notification.EventType.BOARD_COLUMN_ENTERED,
    # «Приём заявок»: a new request waits for its handlers — work arriving,
    # often from somebody who phoned before; and its author, who is usually
    # not on the board at all, hears every answer by mail — accepted,
    # rejected, a duplicate, and the card made of it done.
    Notification.EventType.BOARD_REQUEST_NEW,
    Notification.EventType.BOARD_REQUEST_ACCEPTED,
    Notification.EventType.BOARD_REQUEST_REJECTED,
    Notification.EventType.BOARD_REQUEST_DUPLICATE,
    Notification.EventType.BOARD_REQUEST_DONE,
    # A bug report is exactly the kind of fact this list is for: somebody has
    # to look at it, and the people who must are often not in the application
    # when it arrives.
    Notification.EventType.BUG_REPORTED,
    # «Документация»: somebody has to read, approve or review a document, or
    # the uploader must answer a return. A subscriber's «вышла новая версия»
    # stays in the bell only — it is information the reader asked for, not a
    # duty, and a busy folder would otherwise flood the mailbox.
    Notification.EventType.DOCUMENT_ACK_REQUIRED,
    Notification.EventType.DOCUMENT_APPROVAL_REQUIRED,
    Notification.EventType.DOCUMENT_REVIEW_DUE,
    Notification.EventType.DOCUMENT_VERSION_RETURNED,
}


def get_recipients_for_history_event(history_event):
    """Return the users this history event notifies, using the routing table.

    Public so other modules (currently `realtime`) can address exactly the same
    audience instead of inventing a second routing rule. Returns an empty list
    for history events that are not notification-eligible.
    """
    event_type = HISTORY_EVENT_TYPES.get(history_event.event_type)
    if not event_type:
        return []
    return list(_recipients_for_event(event_type, history_event.act))


def notify_history_event(history_event):
    event_type = HISTORY_EVENT_TYPES.get(history_event.event_type)
    if not event_type:
        return []
    recipients = _recipients_for_event(event_type, history_event.act)
    return create_notifications(
        event_type=event_type,
        act=history_event.act,
        actor=history_event.user,
        recipients=recipients,
        source_key=f'history:{history_event.pk}',
    )


def notify_action_assigned(corrective_action, actor, assignees):
    act = corrective_action.root_analysis.act
    return create_notifications(
        event_type=Notification.EventType.ACTION_ASSIGNED,
        act=act,
        actor=actor,
        recipients=assignees,
        source_key=f'action:{corrective_action.pk}',
        exclude_actor=False,
    )


def notify_comment_added(comment, actor):
    return create_notifications(
        event_type=Notification.EventType.COMMENT_ADDED,
        act=comment.act,
        actor=actor,
        recipients=get_comment_participants(comment.act),
        source_key=f'comment:{comment.pk}',
    )


def notify_protocol_approval_required(protocol, approval, actor):
    """Tell one approver that a new round needs their decision.

    Keyed on the `ProtocolApproval` row, which is immutable and created fresh
    for every revision: a resubmission therefore notifies again, while calling
    this twice for the same round does not. This is the *only* notification an
    approver gets for that duty — the `PROTOCOL_APPROVAL` task it comes with is
    a work-queue entry and deliberately produces none of its own.
    """
    return create_notifications(
        event_type=Notification.EventType.PROTOCOL_APPROVAL_REQUIRED,
        protocol=protocol,
        actor=actor,
        recipients=[approval.user],
        source_key=f'approval:{approval.pk}',
    )


def notify_protocol_returned(protocol, actor):
    """Tell the author their protocol came back, without repeating the reason.

    The return comment stays in `ProtocolApproval.return_comment` and in the
    protocol history, which are the authoritative places to read it; a
    notification says only that the document needs attention.
    """
    return create_notifications(
        event_type=Notification.EventType.PROTOCOL_RETURNED_FOR_REVISION,
        protocol=protocol,
        actor=actor,
        recipients=[protocol.author],
        source_key=f'protocol:{protocol.pk}:revision:{protocol.revision}',
        exclude_actor=False,
    )


def notify_protocol_approved(protocol, actor):
    """Tell the author the protocol is fully approved and archived.

    `exclude_actor=False` is load-bearing: a protocol nobody had to approve is
    archived by its own author's submission, so actor and recipient are then
    legitimately the same person and the notification must still be created.
    """
    return create_notifications(
        event_type=Notification.EventType.PROTOCOL_APPROVED,
        protocol=protocol,
        actor=actor,
        recipients=[protocol.author],
        source_key=f'protocol:{protocol.pk}:revision:{protocol.revision}',
        exclude_actor=False,
    )


def notify_protocol_task_assigned(task, actor, assignees):
    """Tell the assignees of a real protocol task that it now exists.

    Task-sourced, so it links to the task itself rather than to the protocol.
    An approval queue entry is refused outright: it is not work anybody
    performs, and its approver already has a protocol notification.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.PROTOCOL_ACTION:
        raise ValueError('Уведомление о назначении создаётся только для задачи по протоколу.')
    return create_notifications(
        event_type=Notification.EventType.PROTOCOL_TASK_ASSIGNED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}',
        exclude_actor=False,
    )


def notify_act_rejection_task_assigned(task, actor, assignees):
    """Tell every ПДО employee assigned the rejection task that it now exists.

    Task-sourced, keyed on the task itself, so the idempotent
    `ensure_act_rejection_task()` — which only reaches this call the one time
    it really creates the task — can never hand the same person a second
    notification. `exclude_actor=False` because the КО employee who applied the
    decision may themselves work in ПДО, and their own work item must still
    reach them.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.ACT_REJECTION:
        raise ValueError('Уведомление о браке создаётся только для задачи ПДО по браку.')
    return create_notifications(
        event_type=Notification.EventType.ACT_REJECTION_ASSIGNED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}',
        exclude_actor=False,
    )


def notify_act_print_task_assigned(task, actor, assignees):
    """Tell ОТК and the мастера цеха that the decided act is to be printed.

    Task-sourced and keyed on the task, so `ensure_act_print_task()` — which
    reaches this only on the call that really created the task — can never
    hand anybody a second notification for it. `exclude_actor=False`: a КО
    employee lent the ОТК role still gets their own work item.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.ACT_PRINT:
        raise ValueError('Уведомление о печати акта создаётся только для задачи печати акта.')
    return create_notifications(
        event_type=Notification.EventType.ACT_PRINT_ASSIGNED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}',
        exclude_actor=False,
    )


def notify_task_reopened(task, actor, assignees, reopening):
    """Tell a returned task's исполнители that it is back in their work.

    Every source a task may be reopened from (`tasks.services.reopen_task()`,
    a board card through `reopen_card()` included). `TASK`-sourced, keyed on
    the reopening itself — `task:<pk>:reopened:<TaskReopening pk>` — so each
    return tells each person once and a second return tells them again.
    `exclude_actor=True`: whoever returned it knows. The reason is never in
    the text, as a return comment never is: it is read on the task, under
    «История возвратов» (a card's in its «Чат»). Email-eligible — work is
    given back to somebody.
    """
    return create_notifications(
        event_type=Notification.EventType.TASK_REOPENED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}:reopened:{reopening.pk}',
        exclude_actor=True,
    )


def notify_smk_task_assigned(task, actor, assignees):
    """Tell the assignees of a real СМК task that it now exists.

    Task-sourced and keyed on the task, exactly like the protocol and
    rejection variants: an СМК record has no notification of its own, so this
    is the only thing that tells an исполнитель the measure is theirs.
    `exclude_actor=False` because the author of the record may name themselves
    among the assignees, and their own work item must still reach them.
    """
    from tasks.models import Task

    if task.source_type not in (Task.SourceType.SMK, Task.SourceType.SMK_DESIGN):
        raise ValueError('Уведомление СМК создаётся только для задачи по записи СМК.')
    return create_notifications(
        event_type=Notification.EventType.SMK_TASK_ASSIGNED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}',
        exclude_actor=False,
    )


def notify_board_task_assigned(task, actor, assignees):
    """Tell the people a board card was put on that the work is theirs.

    The same shape as `notify_smk_task_assigned()` — task-sourced and keyed on
    the task — with one difference: `exclude_actor=True`. A card somebody puts
    on themselves is work they already know about, so they are not told about
    it. Called by `boards/services.py` inside the card's transaction, once the
    task and its исполнители exist: with every исполнитель when the card is
    created, with only the added ones when it is edited.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_TASK_ASSIGNED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}',
        exclude_actor=True,
    )


def notify_board_task_cancelled(task, actor, assignees):
    """Tell a cancelled card's исполнители that the work was withdrawn.

    Bell only — not in `EMAIL_ELIGIBLE_EVENTS`: nothing is asked of anybody,
    the task simply leaves «Мои задачи». Keyed `task:<pk>:cancelled`, so it can
    never repeat, and `exclude_actor=True`: whoever cancelled knows. Called by
    `boards.services.cancel_card()` inside its transaction, after the task is
    cancelled. The text names the board; the reason stays on the card.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_TASK_CANCELLED,
        task=task,
        actor=actor,
        recipients=assignees,
        source_key=f'task:{task.pk}:cancelled',
        exclude_actor=True,
    )


def notify_board_card_comment(comment, task, actor, recipients):
    """One bell entry per message of a card's «Обсуждение», per recipient.

    `TASK`-sourced on the card's task, so the link is `tasks:detail` → the
    card, like every other board notification; keyed on the message, so one
    message notifies each person once. Bell only. The recipients are the
    caller's (`boards.services.post_card_comment()`: the исполнители and the
    card's author); the author of the message is never told about their own,
    and inactive accounts are dropped here as everywhere. The text names the
    board and never repeats the message.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_CARD_COMMENT,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'board_comment:{comment.pk}',
        exclude_actor=True,
    )


def notify_board_card_mention(comment, task, actor, mentioned):
    """One `BOARD_CARD_MENTION` per person a message of «Чат» names with «@».

    `TASK`-sourced on the card's task and keyed on the message, like
    `notify_board_card_comment()` — its link opens the card on «Чат». Bell and
    mail (`EMAIL_ELIGIBLE_EVENTS`): a mention asks this person to look. The
    caller (`boards.services.post_card_comment()`) passes only readers of the
    board and leaves them out of the ordinary message notification, so a
    person is told once per message; the writer is never told. The text
    names the card and the board and never repeats the message.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_CARD_MENTION,
        task=task,
        actor=actor,
        recipients=mentioned,
        source_key=f'board_comment:{comment.pk}',
        exclude_actor=True,
    )


def notify_board_card_completed(task, actor, recipients):
    """«Карточка ZAP-12 выполнена» for its followers and its author.

    Bell only. Keyed on the task and the moment of completion
    (`task:<pk>:completed:<completed_at>`), so a card an administrator
    reopened and somebody completed again says so again, while one completion
    never notifies twice. Whoever completed it is not told
    (`exclude_actor=True`). Called by `boards.services.complete_card()` inside
    its transaction, after the task is completed; the recipients are
    `selectors.card_audience()`'s.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    completed_at = task.completed_at.isoformat() if task.completed_at else ''
    return create_notifications(
        event_type=Notification.EventType.BOARD_CARD_COMPLETED,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'task:{task.pk}:completed:{completed_at}',
        exclude_actor=True,
    )


def notify_board_subtasks_done(task, actor, recipients, *, closed_at):
    """«Все подзадачи карточки ZAP-12 выполнены» for the card's author and
    исполнители — a question, «завершить?», never an automatic completion.

    `task` is the *parent* card's task, still in work; the caller
    (`boards.services`) calls this only when a subtask's closing left none of
    the card's subtasks open and at least one of them completed. Bell only.
    Keyed on the parent's task and the moment that closing happened
    (`task:<pk>:subtasks_done:<closed_at>`), so the same closing never
    notifies twice, while a subtask reopened and closed again asks again.
    Whoever closed the last one is not told (`exclude_actor=True`).
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    stamp = closed_at.isoformat() if closed_at else ''
    return create_notifications(
        event_type=Notification.EventType.BOARD_SUBTASKS_DONE,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'task:{task.pk}:subtasks_done:{stamp}',
        exclude_actor=True,
    )


def notify_board_due_changed(change, task, actor, recipients):
    """«Срок карточки ZAP-12 перенесён на 30.10.2026» — for the card's author,
    исполнители and followers (`card_audience()`), not whoever moved it.

    Bell only. Keyed on the move (`due_change:<pk>`), so one move tells each
    person once. Neither the reason nor the comment is in the text — they are
    on the card. Called by `boards.services.update_card()` inside the edit's
    transaction, after the history row exists.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_DUE_CHANGED,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'due_change:{change.pk}',
        exclude_actor=True,
    )


def notify_board_due_soon(task, recipients):
    """«Завтра срок карточки ZAP-12» — the исполнители of an open card whose
    срок is the next working day or today. Bell and mail. Keyed on the task
    and the срок (`task:<pk>:due_soon:<срок>`): the daily command asks once
    per срок, and a срок moved asks again. No actor: nobody did it."""
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_DUE_SOON,
        task=task,
        actor=None,
        recipients=recipients,
        source_key=f'task:{task.pk}:due_soon:{task.due_date.isoformat()}',
        exclude_actor=False,
    )


def notify_board_overdue(task, recipients):
    """«Карточка ZAP-12 просрочена» — once per срок, to the исполнители, the
    author and the followers. Bell and mail; keyed `task:<pk>:overdue:<срок>`."""
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    return create_notifications(
        event_type=Notification.EventType.BOARD_OVERDUE,
        task=task,
        actor=None,
        recipients=recipients,
        source_key=f'task:{task.pk}:overdue:{task.due_date.isoformat()}',
        exclude_actor=False,
    )


def notify_board_unblocked(task, actor, recipients, *, blocker_id, blocker_code, cancelled, at):
    """«Карточку ZAP-12 можно начинать: СНБ-14 выполнена» — the people of a
    card that waited for another, once the last open card blocking it is
    completed or cancelled.

    `task` is the *blocked* card's task, still in work; `blocker_id` the card
    whose closing freed it, `cancelled` whether it was cancelled rather than
    completed («СНБ-14 отменена»). `blocker_code` is
    its code for recipients who read its board and `''` for the others, who
    read «карточка другой доски» instead — the caller
    (`boards.services._notify_unblocked()`) splits them. Bell and mail.
    Keyed on the blocked task, the blocker and the moment
    (`task:<pk>:unblocked:<blocker pk>:<at>`), so one closing tells each
    person once and a blocker reopened and closed again tells again. Whoever
    closed the blocker is not told (`exclude_actor=True`).
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    state = 'отменена' if cancelled else 'выполнена'
    stamp = at.isoformat() if at else ''
    return create_notifications(
        event_type=Notification.EventType.BOARD_UNBLOCKED,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'task:{task.pk}:unblocked:{blocker_id}:{stamp}',
        exclude_actor=True,
        context={'blocker_code': blocker_code, 'blocker_state': state},
    )


def notify_board_column_entered(task, actor, recipients, *, column, at):
    """«Карточка ZAP-12 вошла в колонку «Запуск в работу» на доске «X»» — for
    the column's subscribers (`BoardColumnSubscription`) who still read the
    board, never whoever moved it.

    Bell and mail. Keyed on the task, the column and the moment
    (`task:<pk>:column:<column pk>:<at>`): a card that comes back into the
    column later says so again. Called by `boards.services` inside the
    transaction that put the card there — created in it, moved into it, or
    completed (the closing column) — after the people the same action tells
    anyway were left out by the caller, so nobody hears of one move twice.
    The column's name is stored in the text as it is now.
    """
    from tasks.models import Task

    if task.source_type != Task.SourceType.BOARD:
        raise ValueError('Уведомление доски создаётся только для задачи с доски.')
    stamp = at.isoformat() if at else ''
    return create_notifications(
        event_type=Notification.EventType.BOARD_COLUMN_ENTERED,
        task=task,
        actor=actor,
        recipients=recipients,
        source_key=f'task:{task.pk}:column:{column.pk}:{stamp}',
        exclude_actor=True,
        context={'column': column.name},
    )


def notify_board_request_new(board_request, actor, recipients):
    """«Новая заявка на доске «X»: Заявка №N» — for the board's handlers
    (`BoardIntakeHandler`, else its owner), bell and mail.

    Request-sourced: the link opens the request (`boards:request_detail`),
    which leads a handler on to «Входящие». Keyed on the request, so one
    request tells each handler once; whoever filed it is not told even when
    they handle the board's requests.
    """
    return create_notifications(
        event_type=Notification.EventType.BOARD_REQUEST_NEW,
        board_request=board_request,
        actor=actor,
        recipients=recipients,
        source_key=f'request:{board_request.pk}',
        exclude_actor=True,
    )


def notify_board_request_decided(board_request, actor):
    """The author hears the answer: accepted (with the card's code), rejected
    or a duplicate — bell and mail, the event chosen by the request's status.

    Keyed on the request: a request is decided once. A decision the author
    took on their own request (they handle the board too) tells nobody.
    """
    event_type = {
        board_request.Status.ACCEPTED: Notification.EventType.BOARD_REQUEST_ACCEPTED,
        board_request.Status.REJECTED: Notification.EventType.BOARD_REQUEST_REJECTED,
        board_request.Status.DUPLICATE: Notification.EventType.BOARD_REQUEST_DUPLICATE,
    }.get(board_request.status)
    if event_type is None:
        raise ValueError('Уведомление о решении создаётся только для разобранной заявки.')
    return create_notifications(
        event_type=event_type,
        board_request=board_request,
        actor=actor,
        recipients=[board_request.author],
        source_key=f'request:{board_request.pk}',
        exclude_actor=True,
    )


def notify_board_request_done(board_request, actor, *, completed_at):
    """«Заявка №N выполнена» — for the author of an accepted request, when
    the card made of it is completed (`boards.services.complete_card()`).

    Keyed on the completion's time: a card reopened and completed again says
    so again. Bell and mail; the author completing it themselves hears
    nothing.
    """
    stamp = completed_at.isoformat() if completed_at else ''
    return create_notifications(
        event_type=Notification.EventType.BOARD_REQUEST_DONE,
        board_request=board_request,
        actor=actor,
        recipients=[board_request.author],
        source_key=f'request:{board_request.pk}:done:{stamp}',
        exclude_actor=True,
    )


def notify_bug_reported(report, actor, recipients):
    """Tell the accounts responsible for bugs that a report has arrived.

    The same shape as every other `notify_*`: source-keyed on the report, so a
    retried submission of the same row can never notify anybody twice, and
    routed through `create_notifications()` — the bell entry, the real-time
    event and the email delivery all come from there, and this app adds no
    channel of its own.

    `exclude_actor=False` because a person responsible for bugs may well be the
    one who found this one, and their own report must still reach their queue.
    """
    from bugs.models import BugReport

    if not isinstance(report, BugReport):
        raise ValueError('Уведомление об ошибке создаётся только для сообщения об ошибке.')
    return create_notifications(
        event_type=Notification.EventType.BUG_REPORTED,
        bug_report=report,
        actor=actor,
        recipients=recipients,
        source_key=f'bug:{report.pk}',
        exclude_actor=False,
    )


def notify_document_task(task, actor):
    """Tell the one person a document task names that it is theirs.

    Document-sourced rather than task-sourced: the thing to open is the
    document — that is where «Ознакомлен» and «Согласовать» are pressed — and
    the task is only its queue entry. Keyed on the task, so a repeated request
    for the same person and version never notifies twice. One notification per
    task and no separate «задача назначена» — the same one-fact rule the
    protocol approval follows.
    """
    from tasks.models import Task

    event_type = {
        Task.SourceType.DOCUMENT_ACK: Notification.EventType.DOCUMENT_ACK_REQUIRED,
        Task.SourceType.DOCUMENT_APPROVAL: Notification.EventType.DOCUMENT_APPROVAL_REQUIRED,
        Task.SourceType.DOCUMENT_REVIEW: Notification.EventType.DOCUMENT_REVIEW_DUE,
    }.get(task.source_type)
    if event_type is None:
        raise ValueError('Уведомление о документе создаётся только для задачи по документу.')
    return create_notifications(
        event_type=event_type,
        document=task.document_version.document,
        actor=actor,
        recipients=[task.individual_assignee],
        source_key=f'task:{task.pk}',
        exclude_actor=False,
    )


def notify_document_version_returned(version, actor):
    """Tell the uploader their version came back from approval."""
    if version.uploaded_by is None:
        return []
    return create_notifications(
        event_type=Notification.EventType.DOCUMENT_VERSION_RETURNED,
        document=version.document,
        actor=actor,
        recipients=[version.uploaded_by],
        source_key=f'version:{version.pk}',
    )


def notify_document_updated(version, actor, recipients):
    """Tell subscribers that a new version of a document is in force."""
    return create_notifications(
        event_type=Notification.EventType.DOCUMENT_UPDATED,
        document=version.document,
        actor=actor,
        recipients=recipients,
        source_key=f'version:{version.pk}',
    )


def _resolve_source(act, protocol, task, bug_report, document=None, board_request=None):
    """Exactly one source object, and the source type it implies.

    Resolving the type from the object it was given is what keeps
    `source_type` and the stored relation from ever disagreeing — nothing
    passes them separately.
    """
    given = [
        (source_type, source)
        for source_type, source in (
            (Notification.SourceType.ACT, act),
            (Notification.SourceType.PROTOCOL, protocol),
            (Notification.SourceType.TASK, task),
            (Notification.SourceType.BUG, bug_report),
            (Notification.SourceType.DOCUMENT, document),
            (Notification.SourceType.REQUEST, board_request),
        )
        if source is not None
    ]
    if len(given) != 1:
        raise ValueError(
            'Уведомление должно иметь ровно один источник: акт, протокол, '
            'задачу, сообщение об ошибке, документ или заявку.'
        )
    return given[0]


def create_notifications(
    *, event_type, actor, recipients, source_key,
    act=None, protocol=None, task=None, bug_report=None, document=None, board_request=None,
    exclude_actor=True, context=None,
):
    """Create deduplicated in-app notifications and their independent email deliveries.

    Exactly one of `act`, `protocol`, `task`, `bug_report`, `document` or
    `board_request` names
    what the notification is about; `source_type` follows from it. `context`
    is what the text needs beyond the source and is not on it — a board
    column's name, the code of the card that freed another — identifiers and
    names only; it is written into the stored title and message and never
    affects the required action, which is re-read from the source.
    """
    source_type, source = _resolve_source(act, protocol, task, bug_report, document, board_request)
    actor_id = getattr(actor, 'pk', None)
    recipient_ids = {
        recipient.pk
        for recipient in recipients
        if getattr(recipient, 'pk', None)
        and recipient.is_active
        and (not exclude_actor or recipient.pk != actor_id)
    }
    if not recipient_ids:
        return []

    users = get_user_model().objects.filter(
        pk__in=recipient_ids,
        is_active=True,
        userprofile__is_active=True,
    ).order_by('pk')
    text = _event_text(event_type, source_type, source, context)
    created_notifications = []
    with transaction.atomic():
        for recipient in users:
            notification, created = Notification.objects.get_or_create(
                recipient=recipient,
                deduplication_key=f'{event_type}:{source_key}',
                defaults={
                    'actor': actor if actor_id else None,
                    'event_type': event_type,
                    'title': text.title,
                    'message': text.message,
                    'source_type': source_type,
                    SOURCE_FIELDS[source_type]: source,
                },
            )
            if not created:
                # A deduplicated hit is not a new fact: no event for it.
                continue
            created_notifications.append(notification)
            if event_type in EMAIL_ELIGIBLE_EVENTS:
                _create_email_delivery(notification)
            # This is the single place an in-app notification comes into
            # existence, so it is the single place the event is emitted —
            # callers must never emit it again for the same row.
            emit_notification_created(notification)
    return created_notifications


def get_notification_header_state(user):
    """Everything the bell needs, resolved once.

    The single source for both the context processor (full page load) and the
    header fragment endpoint (real-time refresh), so the two can never drift
    apart and the ORM query is not repeated in several places. An anonymous
    user costs no query at all.
    """
    if not getattr(user, 'is_authenticated', False):
        return {'unread_count': 0, 'items': (), 'latest_notification_id': None}

    unread = Notification.objects.filter(recipient=user, is_read=False)
    items = list(
        unread.select_related(*NOTIFICATION_SOURCE_SELECT_RELATED)
        .order_by('-created_at', '-pk')[:HEADER_NOTIFICATION_LIMIT]
    )
    return {
        'unread_count': unread.count(),
        'items': items,
        'latest_notification_id': items[0].pk if items else None,
    }


def mark_notifications_read(user, *, scope, notification_ids=None):
    """Mark this user's unread notifications read and report what changed.

    The single entry point for every read action — one notification, the bell
    menu's shown items, or «отметить все». `notification_ids=None` means «all
    unread». Everything is scoped to `user`, so a foreign id can never be
    marked, and one operation emits at most one aggregated event.
    """
    unread = Notification.objects.filter(recipient=user, is_read=False)
    if notification_ids is not None:
        unread = unread.filter(pk__in=notification_ids)

    with transaction.atomic():
        changed_ids = list(unread.order_by('pk').values_list('pk', flat=True))
        if changed_ids:
            Notification.objects.filter(pk__in=changed_ids).update(
                is_read=True,
                read_at=timezone.now(),
            )
        unread_count = Notification.objects.filter(recipient=user, is_read=False).count()
        if changed_ids:
            # Nothing changed → no event, so a repeated click stays silent.
            emit_notification_read(user, changed_ids, unread_count, scope)
    return changed_ids, unread_count


def get_notification_source(notification):
    """The object a notification is about, chosen by its declared source type.

    Branching is on `source_type`, never on which relation happens to be
    filled: a NULL cannot tell an absent source from a wrong one.
    """
    return getattr(notification, SOURCE_FIELDS[notification.source_type])


def get_required_action(notification):
    return _event_text(
        notification.event_type,
        notification.source_type,
        get_notification_source(notification),
    ).required_action


# A notification about a message opens its source on the tab that shows it:
# `tasks:detail?tab=chat` leads to the board card's «Чат». The query is the
# route's own convention, read by the page it opens; nothing else changes.
EVENT_URL_QUERIES = {
    Notification.EventType.BOARD_CARD_COMMENT: 'tab=chat',
    Notification.EventType.BOARD_CARD_MENTION: 'tab=chat',
}


def get_notification_url(notification, *, absolute=False):
    """The page this notification opens, resolved by source type.

    Built from the stored foreign key id, so rendering a link costs no query
    and no relation has to be loaded. Always a named route — never a
    hard-coded public path. A message of a board card adds `?tab=chat`
    (`EVENT_URL_QUERIES`), so the bell and the mail open its «Чат».
    """
    route, _label = SOURCE_ROUTES[notification.source_type]
    source_id = getattr(notification, f'{SOURCE_FIELDS[notification.source_type]}_id')
    # Positional: every source route takes exactly one integer, whatever the
    # owning app calls it (`pk`, `document_id`).
    path = reverse(route, args=[source_id])
    query = EVENT_URL_QUERIES.get(notification.event_type)
    if query:
        path = f'{path}?{query}'
    if not absolute:
        return path
    return urljoin(f"{settings.APP_BASE_URL.rstrip('/')}/", path.lstrip('/'))


def get_notification_open_label(notification):
    return SOURCE_ROUTES[notification.source_type][1]


def describe_notification_source(notification):
    """A user-facing description of *what* a notification is about.

    One dict for all three source types, so the email renderer needs no
    `source_type` conditional of its own and never dereferences a relation
    belonging to another type:

    - `label` — the identifier a person recognises: «Акт 12-25»,
      «Протокол Качество №3», «Задача №7». Never a source code such as
      `ACT_REJECTION`, and never a raw database id presented as a name.
    - `context` — for a task, what it came from («Брак по акту 12-25»,
      «Протокол Качество №3»); empty for act and protocol sources, whose
      label already says everything.
    - `due_date` / `requires_attachment` — task facts worth putting in an
      assignment email, and `None`/`False` everywhere else.
    """
    source = get_notification_source(notification)
    if notification.source_type == Notification.SourceType.BUG:
        return {
            'label': source.label,
            # The page the reporter was on — the one fact that makes a report
            # actionable, and the reason it is carried into the email too.
            'context': source.page_url,
            'due_date': None,
            'requires_attachment': False,
        }
    if notification.source_type == Notification.SourceType.DOCUMENT:
        return {
            'label': f'Документ {source.title}',
            'context': source.folder.full_path if source.folder_id else '',
            'due_date': None,
            'requires_attachment': False,
        }
    if notification.source_type == Notification.SourceType.REQUEST:
        return {
            'label': source.label,
            # The board it was filed to — the author's own words for it.
            'context': f'Доска «{source.board.name}»',
            'due_date': None,
            'requires_attachment': False,
        }
    if notification.source_type == Notification.SourceType.ACT:
        return {
            'label': f'Акт {source.number}',
            'context': '',
            'due_date': None,
            'requires_attachment': False,
        }
    if notification.source_type == Notification.SourceType.PROTOCOL:
        return {
            'label': f'Протокол {_protocol_label(source)}',
            'context': '',
            'due_date': None,
            'requires_attachment': False,
        }
    return {
        'label': f'Задача №{source.pk}',
        'context': _task_source_context(source),
        'due_date': source.due_date,
        'requires_attachment': bool(source.requires_attachment),
    }


def _task_source_context(task):
    """Where a task came from, in the plant's own words.

    Branching is on `source_type`, like everywhere else, and the wording is the
    business one — «Брак по акту …», not the `ACT_REJECTION` code the column
    stores.
    """
    from tasks.models import Task

    if task.source_type == Task.SourceType.BOARD and task.board_card_id:
        card = task.board_card
        if card.parent_id:
            return f'Доска «{card.board.name}» · подзадача {card.code} карточки {card.parent_code}'
        return f'Доска «{card.board.name}» · карточка {card.code}'
    if task.source_type == Task.SourceType.ACT_REJECTION and task.act_id:
        return f'Брак по акту {task.act.number}'
    if task.source_type == Task.SourceType.ACT_PRINT and task.act_id:
        return f'Решение КО по акту {task.act.number}'
    if task.smk_source_id:
        return task.smk_source.label
    if task.document_version_id:
        return f'Документ {task.document_version.document.title}'
    if task.protocol_id:
        return f'Протокол {_protocol_label(task.protocol)}'
    if task.act_id:
        return f'Акт {task.act.number}'
    return ''


def _create_email_delivery(notification):
    if not getattr(settings, 'EMAIL_NOTIFICATIONS_ENABLED', False):
        status = NotificationDelivery.Status.SKIPPED
        reason = 'Email-уведомления отключены настройкой EMAIL_NOTIFICATIONS_ENABLED.'
    elif not notification.recipient.email.strip():
        status = NotificationDelivery.Status.SKIPPED
        reason = 'У получателя не указан email-адрес.'
    else:
        status = NotificationDelivery.Status.PENDING
        reason = ''
    NotificationDelivery.objects.create(
        notification=notification,
        channel=NotificationDelivery.Channel.EMAIL,
        status=status,
        last_error=reason,
    )


def _recipients_for_event(event_type, act):
    if event_type in {
        Notification.EventType.ACT_SENT_TO_KO,
        Notification.EventType.ACT_RETURNED_TO_KO,
    }:
        # КО is per workshop: the КО of every цех the act has defects in.
        from acts.permissions import ko_roles_for_act
        from tasks.services import active_users_for_roles

        return active_users_for_roles(ko_roles_for_act(act))
    if event_type in {Notification.EventType.ACT_SENT_TO_TO, Notification.EventType.ACT_RETURNED_TO_TO}:
        from acts.permissions import to_roles_for_act
        from tasks.services import active_users_for_roles

        return active_users_for_roles(to_roles_for_act(act))
    if event_type == Notification.EventType.ACT_SENT_TO_OTK:
        # `OTK_REVIEW` is the department's queue, not the author's: any active
        # ОТК employee may review and approve the act, so all of them are told.
        return _active_users_for_role(UserProfile.Role.OTK)
    if event_type == Notification.EventType.ACT_RETURNED_TO_OTK:
        return _returned_otk_recipients(act)
    if event_type == Notification.EventType.ACT_APPROVED:
        return get_act_participants(act)
    return []


def _returned_otk_recipients(act):
    """Who is told a `KO -> CREATED_OTK` rework landed back in ОТК.

    The same ownership rule `acts.permissions.can_work_on_created_otk_act()`
    enforces and `acts/services._move_act_workflow_task()` routes the
    `OTK_REWORK` queue entry by — imported rather than restated, so the person
    who is notified is exactly the person who may act. Its author while the
    author is still an eligible active ОТК employee, and ОТК at large once
    they are not, so a returned act is never left with nobody to fix it.
    """
    from acts.permissions import creator_is_eligible_otk

    if creator_is_eligible_otk(act):
        return [act.created_by]
    return _active_users_for_role(UserProfile.Role.OTK)


def _active_users_for_role(role):
    # Holders today: the profile's own role or one lent by a substitution —
    # `accounts.roles.role_holders_q()`, the same answer the permissions give.
    from accounts.roles import role_holders_q

    return (
        get_user_model().objects.select_related('userprofile')
        .filter(is_active=True, userprofile__is_active=True)
        .filter(role_holders_q(role))
        .distinct()
    )


def get_act_participants(act):
    user_ids = {
        user_id
        for user_id in (
            act.created_by_id,
            act.ko_decision_by_id,
            act.to_analysis_by_id,
        )
        if user_id
    }
    user_ids.update(
        get_user_model().objects.filter(
            actcorrectiveactionassignee__corrective_action__root_analysis__act=act,
        ).values_list('pk', flat=True)
    )
    return get_user_model().objects.select_related('userprofile').filter(pk__in=user_ids)


def get_comment_participants(act):
    from acts.permissions import can_contribute_to_act

    candidates = list(get_act_participants(act))
    status_code = getattr(act.status, 'code', '')
    if status_code == 'KO_REVIEW':
        from acts.permissions import ko_roles_for_act
        from tasks.services import active_users_for_roles

        candidates.extend(active_users_for_roles(ko_roles_for_act(act)))
    elif status_code == 'TO_ANALYSIS':
        from acts.permissions import to_roles_for_act
        from tasks.services import active_users_for_roles

        candidates.extend(active_users_for_roles(to_roles_for_act(act)))
    elif status_code in {'CREATED_OTK', 'OTK_REVIEW'}:
        candidates.append(act.created_by)
    return [user for user in candidates if can_contribute_to_act(act, user)]


def _protocol_label(protocol):
    return f'{protocol.protocol_type.name} №{protocol.number}'


def _protocol_event_text(event_type, protocol):
    label = _protocol_label(protocol)
    return {
        Notification.EventType.PROTOCOL_APPROVAL_REQUIRED: NotificationText(
            f'Требуется согласование протокола {label}',
            f'Протокол {label} ожидает вашего согласования.',
            'Ознакомьтесь с протоколом и согласуйте его или верните на доработку.',
        ),
        Notification.EventType.PROTOCOL_RETURNED_FOR_REVISION: NotificationText(
            f'Протокол {label} возвращён на доработку',
            f'Протокол {label} возвращён на доработку согласующим.',
            'Ознакомьтесь с протоколом и внесите необходимые исправления.',
        ),
        Notification.EventType.PROTOCOL_APPROVED: NotificationText(
            f'Протокол {label} согласован',
            f'Все требуемые согласования получены, протокол {label} помещён в архив.',
            'Дополнительных действий по протоколу не требуется.',
        ),
    }[event_type]


def _task_event_text(event_type, task, context=None):
    """Text for a task-sourced notification, without assuming a protocol.

    Four source types reach this — a protocol decision, a ПДО rejection, an
    СМК measure and a board card — and each has a different record to name. Each branch
    reads its own source relation, so none can dereference another's NULL.
    """
    if event_type == Notification.EventType.ACT_REJECTION_ASSIGNED:
        number = task.act.number
        return NotificationText(
            f'Назначена задача ПДО по браку (акт {number})',
            f'Вы назначены исполнителем задачи ПДО по браку, выявленному актом {number}.',
            'Ознакомьтесь с задачей в системе.',
        )
    if event_type == Notification.EventType.ACT_PRINT_ASSIGNED:
        number = task.act.number
        return NotificationText(
            f'Распечатать акт {number} и передать контроллерам ОТК',
            f'По акту {number} вынесено решение КО. Распечатайте акт и передайте его контроллерам ОТК.',
            'Распечатайте акт и завершите задачу в системе.',
        )
    if event_type == Notification.EventType.TASK_REOPENED:
        if task.board_card_id:
            card = task.board_card
            what = 'Подзадача' if card.parent_id else 'Карточка'
            return NotificationText(
                f'{what} {card.code} возвращена в работу',
                f'{what} {card.code} на доске «{card.board.name}» возвращена в работу: '
                'результат выполнения не принят.',
                'Прочитайте причину возврата в «Чате» карточки и выполните её снова.',
            )
        return NotificationText(
            f'Задача №{task.pk} возвращена в работу',
            f'Задача №{task.pk}, которую вы выполняли, возвращена в работу: '
            'результат выполнения не принят.',
            'Прочитайте причину на вкладке «История возвратов» и выполните задачу снова.',
        )
    if event_type == Notification.EventType.SMK_TASK_ASSIGNED:
        label = task.smk_source.label
        if task.smk_design_finding_id:
            return NotificationText(
                f'Назначена разработка КМ по записи {label}',
                f'Вам поручено разработать корректирующее мероприятие по записи {label}.',
                'Откройте задачу и заполните мероприятие, срок и исполнителей.',
            )
        return NotificationText(
            f'Назначена задача по записи {label}',
            f'Вы назначены исполнителем корректирующего мероприятия по записи {label}.',
            'Ознакомьтесь с задачей в системе',
        )
    if event_type in (
        Notification.EventType.BOARD_TASK_ASSIGNED,
        Notification.EventType.BOARD_TASK_CANCELLED,
        Notification.EventType.BOARD_CARD_COMMENT,
        Notification.EventType.BOARD_CARD_MENTION,
        Notification.EventType.BOARD_CARD_COMPLETED,
        Notification.EventType.BOARD_SUBTASKS_DONE,
        Notification.EventType.BOARD_DUE_CHANGED,
        Notification.EventType.BOARD_DUE_SOON,
        Notification.EventType.BOARD_OVERDUE,
        Notification.EventType.BOARD_UNBLOCKED,
        Notification.EventType.BOARD_COLUMN_ENTERED,
    ):
        return _board_event_text(event_type, task, context or {})
    label = _protocol_label(task.protocol)
    return {
        Notification.EventType.PROTOCOL_TASK_ASSIGNED: NotificationText(
            f'Назначена задача по протоколу {label}',
            f'Вы назначены исполнителем задачи, созданной по протоколу {label}.',
            'Ознакомьтесь с задачей в системе',
        ),
    }[event_type]


# «в понедельник», «во вторник», … — the day a срок falls on, by `weekday()`.
_WEEKDAY_WORDS = (
    'в понедельник', 'во вторник', 'в среду', 'в четверг', 'в пятницу', 'в субботу', 'в воскресенье',
)


def due_day_words(due_date, today=None):
    """«сегодня», «завтра», or the weekday a near срок falls on («в
    понедельник» on a Friday): what «Завтра срок карточки …» says."""
    today = today or timezone.localdate()
    days = (due_date - today).days
    if days == 0:
        return 'сегодня'
    if days == 1:
        return 'завтра'
    return _WEEKDAY_WORDS[due_date.weekday()]


def _board_event_text(event_type, task, context=None):
    """A board card's notification: the board and the card's code («ZAP-12»).

    A subtask is named as one, with the card it lives in: «Назначена
    подзадача ZAP-13 карточки ZAP-12». `context` carries what is not on the
    card — the column a card entered, the card that freed it — and is absent
    when only the required action is asked for.
    """
    context = context or {}
    card = task.board_card
    name = card.board.name
    code = card.code
    if event_type == Notification.EventType.BOARD_UNBLOCKED:
        blocker = context.get('blocker_code') or 'карточка другой доски'
        state = context.get('blocker_state') or 'выполнена'
        return NotificationText(
            f'Карточку {code} можно начинать: {blocker} {state}',
            f'Карточку {code} на доске «{name}» можно начинать: {blocker} {state}, '
            'других открытых блокирующих карточек нет.',
            'Откройте карточку и начните работу.',
        )
    if event_type == Notification.EventType.BOARD_COLUMN_ENTERED:
        column = context.get('column') or ''
        return NotificationText(
            f'Карточка {code} вошла в колонку «{column}» на доске «{name}»',
            f'Карточка {code} вошла в колонку «{column}» на доске «{name}», '
            'за которой вы следите.',
            'Откройте карточку на доске.',
        )
    if event_type == Notification.EventType.BOARD_TASK_ASSIGNED and card.parent_id:
        parent = card.parent_code
        return NotificationText(
            f'Назначена подзадача {code} карточки {parent} на доске «{name}»',
            f'Вы назначены исполнителем подзадачи {code} карточки {parent} на доске «{name}».',
            'Откройте подзадачу на доске.',
        )
    if event_type == Notification.EventType.BOARD_DUE_CHANGED:
        due = f'{task.due_date:%d.%m.%Y}'
        return NotificationText(
            f'Срок карточки {code} перенесён на {due}',
            f'Срок карточки {code} на доске «{name}» перенесён на {due}.',
            'Причина переноса — на карточке. Дополнительных действий не требуется.',
        )
    if event_type == Notification.EventType.BOARD_DUE_SOON:
        when = due_day_words(task.due_date)
        return NotificationText(
            f'{when.capitalize()} срок карточки {code}',
            f'{when.capitalize()}, {task.due_date:%d.%m.%Y}, срок карточки {code} на доске «{name}», '
            'где вы исполнитель.',
            'Завершите карточку на доске или договоритесь о переносе срока.',
        )
    if event_type == Notification.EventType.BOARD_OVERDUE:
        return NotificationText(
            f'Карточка {code} просрочена',
            f'Срок карточки {code} на доске «{name}» — {task.due_date:%d.%m.%Y} — прошёл, а работа не завершена.',
            'Завершите карточку или перенесите срок с причиной.',
        )
    if event_type == Notification.EventType.BOARD_SUBTASKS_DONE:
        return NotificationText(
            f'Все подзадачи карточки {code} выполнены',
            f'Все подзадачи карточки {code} на доске «{name}» выполнены, а сама карточка ещё в работе.',
            'Проверьте результат и завершите карточку, если работа закончена.',
        )
    if event_type == Notification.EventType.BOARD_TASK_ASSIGNED:
        return NotificationText(
            f'Назначена карточка {code} на доске «{name}»',
            f'Вы назначены исполнителем карточки {code} на доске «{name}».',
            'Откройте карточку на доске.',
        )
    if event_type == Notification.EventType.BOARD_TASK_CANCELLED:
        return NotificationText(
            f'Карточка {code} отменена на доске «{name}»',
            f'Карточка {code}, где вы исполнитель, отменена на доске «{name}». '
            'Задача закрыта без выполнения.',
            'Причина отмены — на карточке. Дополнительных действий не требуется.',
        )
    if event_type == Notification.EventType.BOARD_CARD_MENTION:
        return NotificationText(
            f'Вас упомянули в карточке {code} на доске «{name}»',
            f'Вас упомянули в обсуждении карточки {code} (задача №{task.pk}) на доске «{name}».',
            'Откройте обсуждение карточки и ответьте, если нужно.',
        )
    if event_type == Notification.EventType.BOARD_CARD_COMPLETED:
        return NotificationText(
            f'Карточка {code} выполнена',
            f'Карточка {code} на доске «{name}», за которой вы следите, выполнена.',
            'Результат — на карточке. Дополнительных действий не требуется.',
        )
    return NotificationText(
        f'Новое сообщение в карточке {code} на доске «{name}»',
        f'В обсуждении карточки {code} (задача №{task.pk}) на доске «{name}» появилось новое сообщение.',
        'Откройте карточку, чтобы прочитать обсуждение.',
    )


def _event_text(event_type, source_type, source, context=None):
    if source_type == Notification.SourceType.PROTOCOL:
        return _protocol_event_text(event_type, source)
    if source_type == Notification.SourceType.TASK:
        return _task_event_text(event_type, source, context)
    if source_type == Notification.SourceType.BUG:
        return _bug_event_text(event_type, source)
    if source_type == Notification.SourceType.DOCUMENT:
        return _document_event_text(event_type, source)
    if source_type == Notification.SourceType.REQUEST:
        return _request_event_text(event_type, source)
    return _act_event_text(event_type, source)


def _request_event_text(event_type, board_request):
    """A request's notification: «Заявка №N» and its board.

    The request's own title is not repeated — the board's card notifications
    name a card by its code and never by its title, and a request follows the
    same rule; the page shows the rest. Neither is the reason of a refusal:
    it is on the request's page. A card's code is named, as the request's
    page does for its author.
    """
    label = board_request.label
    name = board_request.board.name
    card = board_request.card if board_request.card_id else None
    if event_type == Notification.EventType.BOARD_REQUEST_NEW:
        author = board_request.author.get_full_name() or board_request.author.get_username()
        return NotificationText(
            f'Новая заявка на доске «{name}»: {label}',
            f'{label} от {author} ждёт разбора во «Входящих» доски «{name}».',
            'Откройте заявку: примите её в работу, отклоните с причиной или отметьте дублем.',
        )
    if event_type == Notification.EventType.BOARD_REQUEST_ACCEPTED:
        code = card.code if card else ''
        return NotificationText(
            f'{label} принята в работу: карточка {code}',
            f'Ваша {label.lower()} на доске «{name}» принята в работу — карточка {code}.',
            'Дополнительных действий не требуется. Ход работы виден на странице заявки.',
        )
    if event_type == Notification.EventType.BOARD_REQUEST_REJECTED:
        return NotificationText(
            f'{label} отклонена',
            f'Ваша {label.lower()} на доске «{name}» отклонена.',
            'Причина — на странице заявки.',
        )
    if event_type == Notification.EventType.BOARD_REQUEST_DUPLICATE:
        duplicate = board_request.duplicate_of.code if board_request.duplicate_of_id else ''
        return NotificationText(
            f'{label} — дубль карточки {duplicate}',
            f'Ваша {label.lower()} на доске «{name}» повторяет карточку {duplicate}, '
            'которая уже в работе.',
            'Ход работы по карточке виден на странице заявки.',
        )
    code = card.code if card else ''
    return NotificationText(
        f'{label} выполнена',
        f'Карточка {code} по вашей {label.lower().replace("заявка", "заявке")} на доске «{name}» выполнена.',
        'Результат — на странице заявки. Дополнительных действий не требуется.',
    )


def _document_event_text(event_type, document):
    title = document.title
    return {
        Notification.EventType.DOCUMENT_ACK_REQUIRED: NotificationText(
            f'Ознакомьтесь с документом «{title}»',
            f'Вас просят ознакомиться с документом «{title}».',
            'Откройте документ, прочитайте его и нажмите «Ознакомлен».',
        ),
        Notification.EventType.DOCUMENT_APPROVAL_REQUIRED: NotificationText(
            f'Требуется согласование документа «{title}»',
            f'Новая версия документа «{title}» ожидает вашего согласования.',
            'Откройте документ и согласуйте версию или верните её с комментарием.',
        ),
        Notification.EventType.DOCUMENT_REVIEW_DUE: NotificationText(
            f'Подходит срок пересмотра документа «{title}»',
            f'Документ «{title}» нужно пересмотреть: подходит дата пересмотра.',
            'Проверьте актуальность документа, загрузите новую версию или перенесите дату пересмотра.',
        ),
        Notification.EventType.DOCUMENT_VERSION_RETURNED: NotificationText(
            f'Версия документа «{title}» возвращена',
            f'Загруженная вами версия документа «{title}» возвращена согласующим.',
            'Ознакомьтесь с причиной возврата на странице документа.',
        ),
        Notification.EventType.DOCUMENT_UPDATED: NotificationText(
            f'Новая версия документа «{title}»',
            f'Вступила в силу новая версия документа «{title}».',
            'Откройте документ, чтобы посмотреть изменения.',
        ),
    }[event_type]


def _bug_event_text(event_type, report):
    """Text for the one bug event. The report's own wording is not repeated
    here: the bell shows a short line and the page shows the message in full,
    so a long report never becomes an unreadable notification."""
    reporter = report.reporter.get_full_name() or report.reporter.get_username()
    return {
        Notification.EventType.BUG_REPORTED: NotificationText(
            f'{report.label}',
            f'{reporter} сообщил об ошибке в системе.',
            'Откройте сообщение и разберите описанную проблему.',
        ),
    }[event_type]


def _act_event_text(event_type, act):
    from acts.workshops import uses_combined_to

    number = act.number
    if uses_combined_to(act):
        combined_texts = {
            Notification.EventType.ACT_SENT_TO_TO: NotificationText(
                f'Акт {number} передан на проработку ТО',
                f'Акт {number} ожидает решений по дефектам и анализа технологического отдела.',
                'Внесите решения и анализ, назначьте мероприятия.',
            ),
            Notification.EventType.ACT_SENT_TO_OTK: NotificationText(
                f'Акт {number} передан на проверку ОТК',
                f'Проработка ТО по акту {number} завершена и ожидает проверки ОТК.',
                'Проверьте решения и анализ, утвердите акт либо верните его в ТО.',
            ),
        }
        if event_type in combined_texts:
            return combined_texts[event_type]
    texts = {
        Notification.EventType.ACT_SENT_TO_KO: NotificationText(
            f'Акт {number} передан в КО',
            f'Акт {number} ожидает рассмотрения конструкторским отделом.',
            'Рассмотрите акт и внесите решение КО.',
        ),
        Notification.EventType.ACT_SENT_TO_TO: NotificationText(
            f'Акт {number} передан в ТО',
            f'По акту {number} принято решение КО, требуется анализ технологического отдела.',
            'Проведите анализ ТО и назначьте мероприятия.',
        ),
        Notification.EventType.ACT_SENT_TO_OTK: NotificationText(
            f'Акт {number} передан на проверку ОТК',
            f'Анализ ТО по акту {number} завершён и ожидает проверки ОТК.',
            'Проверьте анализ и утвердите акт либо верните его в ТО.',
        ),
        Notification.EventType.ACT_RETURNED_TO_OTK: NotificationText(
            f'Акт {number} возвращён в ОТК',
            f'Акт {number} возвращён в ОТК на доработку.',
            'Ознакомьтесь с комментарием возврата и внесите исправления.',
        ),
        Notification.EventType.ACT_RETURNED_TO_KO: NotificationText(
            f'Акт {number} возвращён в КО',
            f'Акт {number} возвращён в КО на доработку.',
            'Ознакомьтесь с комментарием возврата и уточните решение.',
        ),
        Notification.EventType.ACT_RETURNED_TO_TO: NotificationText(
            f'Акт {number} возвращён в ТО',
            f'Акт {number} возвращён в ТО на доработку.',
            'Ознакомьтесь с комментарием возврата и уточните анализ.',
        ),
        Notification.EventType.ACTION_ASSIGNED: NotificationText(
            f'Назначено мероприятие по акту {number}',
            f'Вы назначены исполнителем мероприятия по акту {number}.',
            'Ознакомьтесь с назначением в системе.',
        ),
        Notification.EventType.ACT_APPROVED: NotificationText(
            f'Акт {number} утверждён',
            f'Акт {number} утверждён и перемещён в архив.',
            'Дополнительных действий по акту не требуется.',
        ),
        Notification.EventType.COMMENT_ADDED: NotificationText(
            f'Новый комментарий к акту {number}',
            f'К акту {number} добавлен новый комментарий.',
            'Откройте акт, чтобы прочитать комментарий.',
        ),
    }
    return texts[event_type]
