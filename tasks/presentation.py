"""How a task's origin and its real outcome are shown, in one place.

The registry, the live fragment and the task page all need the same two
answers — «откуда эта задача» and «что с ней на самом деле стало» — and a task
can come from an act or from either kind of protocol row. Branching on
`source_type` in each template would mean three copies of the same conditional
drifting apart, so it happens here once and the templates render the result.

Reads only, and never a permission check. Links are built with `reverse()`, so
a moved route follows automatically and no public URL is spelled out.
"""

from django.urls import reverse

from ecosystem.attachments import format_file_size
from protocols.selectors import APPROVAL_STATUS_VARIANTS

from .models import Task
from .permissions import can_delete_task_attachment, readable_journal_act_ids


def board_card_url(task, tab=''):
    """Where a `BOARD` task lives: its card's sub-board, with the panel open.

    The one place that address is built — `tasks:detail` redirects here, the
    registry's «Источник» links here. Only a route name and the
    `Task.board_card` relation (its `board_id` and `sub_board_id`) are read,
    exactly as `acts:detail` and `protocols:detail` are named elsewhere in this
    module; `tasks` never imports `boards`. `tab` names the panel's tab to
    open («Чат» after a message, or after an older attachment of the task is
    removed; the old `files` is «Чат» showing its files); the board reads it
    and falls back to «Описание» for anything it does not know.
    """
    card = task.board_card
    board_url = reverse('boards:sub_board', args=[card.board_id, card.sub_board_id])
    url = f'{board_url}?card={task.board_card_id}'
    return f'{url}&tab={tab}' if tab else url


def describe_task_source(task):
    """`{'label', 'url'}` for whatever produced this task.

    Branching is on `source_type`, never on which nullable relation happens to
    be filled: a NULL cannot tell an absent origin from a wrong one.
    """
    if task.source_type in {
        Task.SourceType.ACT,
        Task.SourceType.ACT_WORKFLOW,
        Task.SourceType.ACT_REJECTION,
        Task.SourceType.ACT_PRINT,
        Task.SourceType.ACT_JOURNAL,
    }:
        if task.act_id is None:
            return {'label': '', 'url': ''}
        return {'label': task.act.number or 'Акт б/н', 'url': reverse('acts:detail', args=[task.act_id])}
    if task.source_type in (Task.SourceType.SMK, Task.SourceType.SMK_DESIGN):
        if task.smk_source_id is None:
            return {'label': '', 'url': ''}
        return {
            'label': task.smk_source.label,
            'url': reverse('smk:detail', args=[task.smk_source_id]),
        }
    if task.source_type == Task.SourceType.BUG:
        if task.bug_report_id is None:
            return {'label': '', 'url': ''}
        return {
            'label': task.bug_report.label,
            'url': reverse('bugs:detail', args=[task.bug_report_id]),
        }
    if task.is_document_task:
        if task.document_version_id is None:
            return {'label': '', 'url': ''}
        document = task.document_version.document
        return {
            'label': document.title,
            'url': reverse('documents:document_detail', args=[document.pk]),
        }
    if task.source_type == Task.SourceType.BOARD:
        if task.board_card_id is None:
            return {'label': '', 'url': ''}
        # «Доска «Запуск заказов» · ZAP-12»: the board, and the card the way
        # people name it (`BoardCard.code`); a subtask adds the card it lives
        # in — «Доска «X» · ZAP-13 · подзадача ZAP-12».
        card = task.board_card
        label = f'Доска «{card.board.name}» · {card.code}'
        if card.parent_id:
            label = f'{label} · подзадача {card.parent_code}'
        return {'label': label, 'url': board_card_url(task)}
    if task.protocol_id is None:
        return {'label': '', 'url': ''}
    return {
        'label': f'{task.protocol.protocol_type.name} №{task.protocol.number}',
        'url': reverse('protocols:detail', args=[task.protocol_id]),
    }


def get_task_approval(task):
    """The `ProtocolApproval` this queue entry belongs to, or `None`."""
    if task.source_type != Task.SourceType.PROTOCOL_APPROVAL:
        return None
    # A reverse one-to-one raises rather than returning None when absent.
    return getattr(task, 'protocol_approval', None)


def describe_task_state(task):
    """What the «Статус» column says — the *business* result, not the queue's.

    For an ordinary task that is its own workflow status. An approval task is
    only a work-queue entry: it is closed as «Выполнено» both when the person
    approved and when someone else returned the protocol and cancelled their
    round. `ProtocolApproval` is the authoritative answer in that case, so a
    cancelled approval is never presented as one that was given.
    """
    approval = get_task_approval(task)
    if approval is not None:
        return {
            'label': approval.get_status_display(),
            'variant': APPROVAL_STATUS_VARIANTS.get(approval.status, 'pending'),
        }
    return {
        'label': str(task.status),
        'variant': '',
        # The same pill the other registries draw a state with.
        'badge': TASK_STATUS_BADGES.get(task.status.code, 'in_progress'),
    }


# `TaskStatus.code` → the `.status-badge--*` tint: blue running, green done,
# grey withdrawn — the colours the СМК registry already uses for the same
# meanings.
TASK_STATUS_BADGES = {
    'IN_PROGRESS': 'in_progress',
    'COMPLETED': 'completed',
    'CANCELLED': 'archived',
}


def describe_task_type(task):
    """«Тип задачи» for the registry and the task page.

    An `ACT_WORKFLOW` row names the stage it stands for — «Этап обработки акта:
    решение» — because four of them share one source type and the act
    number alone does not say what is being asked. Read from the stored
    `workflow_stage`, so an archived entry keeps its historical meaning.
    """
    label = task.get_source_type_display()
    if task.source_type == Task.SourceType.ACT_WORKFLOW and task.workflow_stage:
        from acts.stages import WORKFLOW_TASK_STAGE_LABELS
        stage = WORKFLOW_TASK_STAGE_LABELS.get(task.workflow_stage, task.get_workflow_stage_display())
        # Only the first letter: «решение», never «рассмотрение ко».
        return f'{label}: {stage[:1].lower()}{stage[1:]}'
    return label


def describe_task_rows(tasks, user):
    """Use the same act visibility for the registry, preview and full task."""
    readable = readable_journal_act_ids(user, tasks)
    rows = []
    for task in tasks:
        row = describe_task(task)
        if task.is_act_journal_task:
            if task.act_id in readable:
                row['journal'] = task.journal_snapshot
            else:
                row['source'] = {'label': '', 'url': ''}
        rows.append(row)
    return rows


def describe_task(task):
    """One registry row: the task plus its source and its real state."""
    return {
        'task': task,
        'type_label': describe_task_type(task),
        'source': describe_task_source(task),
        'state': describe_task_state(task),
    }


def task_attachment_cards(task, user):
    """Stored attachments, each with the size label and the delete right.

    Read by the task page and by the board's card panel — one list, so the two
    can never show a file differently. `can_delete` is answered by
    `tasks.permissions`, the same function the endpoint re-asks: the cross is a
    shortcut to a permitted action, never the permission itself.
    """
    attachments = list(task.attachments.select_related('uploaded_by'))
    for attachment in attachments:
        # The task is already in hand; never let a card re-fetch it row by row.
        attachment.task = task
    # The answer depends on the task and the user alone, so it is asked once
    # rather than once per file — but it is asked through the very function the
    # endpoint re-asks, so the two can never drift apart.
    can_delete = bool(attachments) and can_delete_task_attachment(attachments[0], user)
    return [
        {
            'object': attachment,
            'formatted_size': format_file_size(attachment.file_size),
            'can_delete': can_delete,
        }
        for attachment in attachments
    ]
