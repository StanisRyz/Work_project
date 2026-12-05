"""Shared read-side state for the task registry.

The full page and the live fragment must never answer differently, so both go
through :func:`build_task_list_state`. The builder separates the assigned work
queue from the global authenticated read scope on the server.
"""

import re

from django.db.models import Case, Exists, IntegerField, OuterRef, Q, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Task
from .permissions import can_use_boards, get_readable_tasks_queryset, get_visible_tasks_queryset
from .presentation import describe_task


TABS = ('my', 'all', 'archive')
# «Тип задачи», not «Статус». The registry filters on the task's *origin*
# here; the task's own workflow status is a separate column, and conflating
# the two is what this replaces.
SOURCE_TYPE_CHOICES = ('', *Task.SourceType.values)
DUE_CHOICES = ('', 'overdue', 'not_overdue')
# The same `field` / `-field` values `sortable_th` writes on every registry.
# «nearest»/«farthest» are the older spelling of the deadline order, still
# accepted so a remembered or bookmarked list keeps its order.
SORT_CHOICES = ('', 'due', '-due', 'number', '-number', 'nearest', 'farthest')
SORT_ALIASES = {'nearest': 'due', 'farthest': '-due'}
SORT_ORDERS = {
    'due': ('due_date', 'pk'),
    '-due': ('-due_date', 'pk'),
    'number': ('pk',),
    '-number': ('-pk',),
}


# «ZAP-12», «zap-12», «ПДО-7»: a board's code, a dash, the card's number.
_CARD_CODE = re.compile(r'^\s*([0-9A-Za-zА-Яа-яЁё]+)\s*-\s*(\d+)\s*$')


def board_card_code_filter(term, prefix=''):
    """A `BOARD` task by its card's code («ZAP-12», any case) — or `None`.

    `None` when the term is not shaped like a code, so the caller adds
    nothing. Codes are stored upper case (`boards.services.clean_board_code()`),
    so the term is upper-cased here and compared exactly — on SQLite too, whose
    `UPPER()` would not fold Cyrillic. `prefix` walks from another model to the
    task's card: the board's own filter runs over tasks as well, so it passes
    nothing. Visibility is the caller's queryset; this only narrows it.
    """
    match = _CARD_CODE.match(term or '')
    if match is None:
        return None
    code, number = match.group(1).upper(), int(match.group(2))
    return Q(**{
        f'{prefix}board_card__board__code': code,
        f'{prefix}board_card__number': number,
        f'{prefix}source_type': Task.SourceType.BOARD,
    })


def board_field_value_filter(term):
    """A `BOARD` task whose card holds `term` in a text field — or `None`.

    The one rule of what is searched by a card's own field values: a
    substring, whatever the case, of the value of a **live** text field
    («3-1579» of «Номер заявки») — an archived field is no longer what the
    board says about its cards, and numbers, dates and list options are
    found through the board's field filters instead. The board's own search
    (`boards.selectors.card_search_q()`), the registry's «Источник» and the
    topbar search all ask this. One `Exists()` inside the caller's query: it
    adds no query and no repeated row, and visibility stays the caller's
    queryset — this only narrows it. `None` for an empty term.
    """
    from boards.models import BoardCardFieldValue, BoardField

    term = (term or '').strip()
    if not term:
        return None
    values = BoardCardFieldValue.objects.filter(
        card=OuterRef('board_card'),
        field__kind=BoardField.Kind.TEXT,
        field__is_archived=False,
        value_text__icontains=term,
    )
    return Q(Exists(values), source_type=Task.SourceType.BOARD)


def _source_search_filter(term):
    """Find a task by the number of the act or protocol behind it.

    Deliberately small: «АОК-2026-00034», «Качество», «Качество №7», «№7» and
    a bare «7» are what people type, and no full-text machinery is involved.
    An explicit «№» splits the term, so a type and a number narrow each other;
    without one the term is tried as a type name or as a number. An СМК record
    is «СМК №4» or a bare number, matched on its own identifier — it has no
    type series of its own to narrow by.
    """
    head, separator, tail = term.partition('№')
    # A board task is found by the name of its board or its card's code
    # («ZAP-12») — what its «Источник» column shows — and by the value of a
    # text field of its card («3-1579» of «Номер заявки»).
    criteria = Q(act__number__icontains=term) | Q(board_card__board__name__icontains=term)
    for board_criteria in (board_card_code_filter(term), board_field_value_filter(term)):
        if board_criteria is not None:
            criteria |= board_criteria
    smk = Q()
    if separator:
        name, number = head.strip(), tail.strip()
        protocol = Q()
        if name:
            protocol &= Q(protocol__protocol_type__name__icontains=name)
        if number.isdigit():
            protocol &= Q(protocol__number=int(number))
        if number.isdigit() and (not name or 'смк' in name.lower()):
            smk = Q(smk_source_id=int(number))
    else:
        protocol = Q(protocol__protocol_type__name__icontains=term)
        if term.isdigit():
            protocol |= Q(protocol__number=int(term))
            smk = Q(smk_source_id=int(term))
    # An empty `Q()` would widen the search to everything instead of adding
    # nothing, so it is never combined in.
    for extra in (protocol, smk):
        if extra:
            criteria |= extra
    return criteria


def _assignee_search_filter(term):
    """Find a task by the person standing on it as исполнитель.

    «Иванов», «Иван», «Иванов Иван» and «Иван Иванов» are what people type, so
    the term is split into words and every word must match the *same*
    исполнитель — on their surname, their first name or their login. Order
    carries no meaning, and a word that matches nobody on the task rules the
    task out.

    The login is searched too, and not as an afterthought: an account with no
    name filled in is shown by its login everywhere on screen
    (`people.person_name`), so leaving it out would make those employees
    unsearchable by the only name the registry ever displays for them.

    Returns a single `Q` on purpose, and the caller must apply it in one
    `filter()`. Two separate calls would join `assignees` twice and let each
    word find a *different* person — «Иванов Пётр» would then match a task
    Иванов and Пётр merely happen to share.
    """
    criteria = Q()
    for word in term.split():
        criteria &= (
            Q(assignees__user__last_name__icontains=word)
            | Q(assignees__user__first_name__icontains=word)
            | Q(assignees__user__username__icontains=word)
        )
    return criteria


def build_task_list_state(user, query_params):
    """Return everything the registry needs for `user` and these GET params."""
    today = timezone.localdate()

    tab = query_params.get('tab', 'my')
    if tab not in TABS:
        tab = 'my'
    selected = {
        # Who is standing on the task, not which task it is: «№ задачи» used to
        # live here and answered a question a person almost never has — they
        # know the work by whose it is, not by its primary key.
        'assignee': query_params.get('assignee', '').strip(),
        'source': query_params.get('source', '').strip(),
        'source_type': query_params.get('source_type', ''),
        'due': query_params.get('due', ''),
        'sort': query_params.get('sort', ''),
    }
    if selected['source_type'] not in SOURCE_TYPE_CHOICES:
        selected['source_type'] = ''
    if selected['due'] not in DUE_CHOICES:
        selected['due'] = ''
    if selected['sort'] not in SORT_CHOICES:
        selected['sort'] = ''

    if tab == 'my':
        tasks = get_visible_tasks_queryset(user)
        tasks = tasks.filter(assignees__user=user)
    else:
        tasks = get_readable_tasks_queryset(user)
        if tab == 'archive':
            tasks = tasks.filter(status__is_final=True)
        else:
            tasks = tasks.exclude(status__is_final=True)
    # `is_final`, not `code='COMPLETED'`: «Архив» is where a task that is over
    # lives, and a task can be over without having been done — a `CANCELLED`
    # one was withdrawn when the document behind it was corrected. Asking the
    # flag is what keeps a cancelled task out of «Мои задачи» without naming
    # every final code here.
    if tab != 'archive':
        tasks = tasks.exclude(status__is_final=True)

    if selected['assignee']:
        # One `filter()`, and `distinct()` because the join is multi-valued: a
        # task whose исполнители all match the term is still one row.
        tasks = tasks.filter(_assignee_search_filter(selected['assignee'])).distinct()
    if selected['source_type']:
        tasks = tasks.filter(source_type=selected['source_type'])
    if selected['source']:
        tasks = tasks.filter(_source_search_filter(selected['source'])).distinct()
    if selected['due'] == 'overdue':
        tasks = tasks.filter(due_date__lt=today)
    elif selected['due'] == 'not_overdue':
        tasks = tasks.filter(due_date__gte=today)

    order = SORT_ORDERS.get(SORT_ALIASES.get(selected['sort'], selected['sort']))
    if order:
        tasks = tasks.order_by(*order)
    elif tab == 'archive':
        # Newest first by when the task actually ended: a cancelled one has no
        # `completed_at` — it was never performed — so `cancelled_at` stands in
        # for it rather than letting a NULL decide the order.
        tasks = tasks.annotate(
            closed_at=Coalesce('completed_at', 'cancelled_at')
        ).order_by('-closed_at', 'pk')
    else:
        tasks = tasks.annotate(
            overdue_order=Case(
                When(due_date__lt=today, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).order_by('overdue_order', 'due_date', 'pk')

    # «Что сделать» and «Исполнители» are columns now: one query for every
    # row's people instead of one per row.
    tasks = tasks.prefetch_related('assignees__user')

    # The unfiltered size of each tab, for the counts beside the tab names —
    # the same three querysets the tabs open, before any filter.
    readable = get_readable_tasks_queryset(user)
    tab_counts = {
        'my': get_visible_tasks_queryset(user).filter(assignees__user=user)
        .exclude(status__is_final=True).distinct().count(),
        'all': readable.exclude(status__is_final=True).count(),
        'archive': readable.filter(status__is_final=True).count(),
    }

    tab_urls = {}
    for tab_name in TABS:
        query = query_params.copy()
        query['tab'] = tab_name
        tab_urls[tab_name] = f'?{query.urlencode()}'
    sort_query = query_params.copy()
    sort_query['sort'] = 'farthest' if selected['sort'] == 'nearest' else 'nearest'

    rows = [describe_task(task) for task in tasks]
    grouped = tab != 'archive' and not order and query_params.get('layout') != 'flat'
    row_groups = []
    if grouped:
        groups = {key: [] for key in ('late', 'today', 'upcoming', 'unset')}
        for row in rows:
            due = row['task'].due_date
            group = 'unset' if not due else 'late' if due < today else 'today' if due == today else 'upcoming'
            groups[group].append(row)
        labels = {'late': 'Просроченные', 'today': 'На сегодня', 'upcoming': 'Предстоящие', 'unset': 'Без срока'}
        row_groups = [(key, labels[key], group_rows) for key, group_rows in groups.items() if group_rows]
    else:
        row_groups = [('all', '', rows)]

    return {
        'tab': tab,
        'selected': selected,
        'tasks': tasks,
        # The rows the templates render: the same queryset, each task paired
        # with its source label, link and real state. Building it here is what
        # keeps the full page and the live fragment identical.
        'rows': rows,
        'row_groups': row_groups,
        'grouped': grouped,
        # «Доска» only for whoever uses boards — presentation; the
        # rows themselves already come from the permission-checked queryset.
        'source_type_options': [
            (value, label) for value, label in Task.SourceType.choices
            if value != Task.SourceType.BOARD or can_use_boards(user)
        ],
        'today': today,
        'tab_urls': tab_urls,
        'tab_counts': tab_counts,
        'reset_url': f'?tab={tab}',
        'sort_url': f'?{sort_query.urlencode()}',
        # What the column headers' arrows read (`sortable_th`), with the old
        # spelling translated so an arrow still shows for it.
        'sort': SORT_ALIASES.get(selected['sort'], selected['sort']),
        'list_query': query_params.urlencode(),
    }
