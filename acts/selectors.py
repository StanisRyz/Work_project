"""Shared read-side state for the acts registry and the act detail page.

Both the full page and every live fragment go through these helpers, so a
refreshed block can never disagree with what a reload would render, and act
visibility is always decided by `acts.permissions`, never by the browser.
"""

from calendar import monthrange
from datetime import date, datetime, time, timedelta

from django.core.paginator import Paginator
from django.db.models import Case, Count, DateField, F, Max, Min, OuterRef, Q, Subquery, Sum, Value, When
from django.db.models.functions import Coalesce, Trunc
from django.utils import timezone

from references.models import ActStatus

from .models import Act, ActDefect, ActHistoryEvent
from .stages import ACT_STAGE_LABELS, status_label
from .workshops import uses_combined_to
from .permissions import (
    can_clear_all_acts,
    can_create_act,
    get_all_visible_acts_queryset,
    get_archived_acts_queryset,
)
from .services import get_visible_acts_for_user


SCOPES = ('my', 'all', 'archive')
DUE_CHOICES = ('', 'overdue', 'not_overdue')

# `?sort=` → ORDER BY. A key outside this map is ignored, so the parameter can
# never name a column the registry does not show. `pk` breaks every tie, so
# two acts created in the same second keep a stable order between refreshes.
# «date» is the column the tab shows: creation, or approval in «Архив».
SORTS = {
    'number': ('number',),
    'date': ('created_at',),
    'customer': ('customer',),
    'status': ('status__sort_order',),
    'due': ('due_date',),
}
ARCHIVE_DATE_SORT = ('approved_at',)

# The KPI strip is also a set of shortcuts: each counter applies exactly the
# filter it counts. Status counters name a status *code*, resolved to the id
# the status filter speaks.
KPI_STATUS_CODES = {
    'created_otk': 'CREATED_OTK',
    'ko_review': 'KO_REVIEW',
    'to_analysis': 'TO_ANALYSIS',
}


def _ordering(sort, scope):
    """(accepted sort, ORDER BY fields) for a raw `?sort=` value."""
    field = sort.lstrip('-')
    if field not in SORTS:
        return '', None
    columns = ARCHIVE_DATE_SORT if field == 'date' and scope == 'archive' else SORTS[field]
    prefix = '-' if sort.startswith('-') else ''
    return sort, [f'{prefix}{column}' for column in columns] + [f'{prefix}pk']

# The route the act travels, and which step each status sits on.
ROUTE_STEPS = tuple((name, code) for code, name in ACT_STAGE_LABELS.items())


ROUTE_INDEX = {
    'CREATED_OTK': 0,
    'KO_REVIEW': 1,
    'TO_ANALYSIS': 2,
    'OTK_REVIEW': 3,
    'ACTIONS_ASSIGNED': 3,
    'ARCHIVED': 4,
}


def route_definition(combined=False):
    if combined:
        return tuple((name, code) for name, code in ROUTE_STEPS if code != 'KO_REVIEW')
    return ROUTE_STEPS


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------

def _tab_counts(user, active_acts):
    return {
        'my': active_acts.exclude(status__code='ARCHIVED').count(),
        'all': get_all_visible_acts_queryset(user).exclude(status__code='ARCHIVED').count(),
        'archive': get_archived_acts_queryset(user).count(),
    }


def build_act_list_state(user, query_params):
    """Return everything the registry needs for `user` and these GET params."""
    scope = query_params.get('scope', 'my')
    if scope not in SCOPES:
        scope = 'my'

    active_acts = get_visible_acts_for_user(user)
    if scope == 'archive':
        visible_acts = get_archived_acts_queryset(user)
    elif scope == 'all':
        visible_acts = get_all_visible_acts_queryset(user).select_related(
            'created_by', 'priority', 'status'
        ).exclude(status__code='ARCHIVED')
    else:
        visible_acts = active_acts.exclude(status__code='ARCHIVED')
    has_visible_acts = visible_acts.exists()
    today = timezone.localdate()

    status = query_params.get('status')
    if status and not str(status).isdigit():
        status = ''
    act_type = query_params.get('act_type', '')
    due = query_params.get('due', '')
    search = query_params.get('search', '').strip()
    if due not in DUE_CHOICES:
        due = ''
    if act_type not in Act.Type.values:
        act_type = ''

    acts = visible_acts
    if act_type:
        acts = acts.filter(act_type=act_type)
    if search:
        # Canonical ownership: the number, the nomenclature and the customer
        # belong to the act, ЗНП and the party number to its defects. Every
        # defect matches, not just the first one, so `distinct()` collapses
        # the join.
        acts = acts.filter(
            Q(number__icontains=search)
            | Q(nomenclature__icontains=search)
            | Q(customer__icontains=search)
            | Q(defects__znp_number__icontains=search)
            | Q(defects__party_number__icontains=search)
        ).distinct()
    # The KPI strip counts this set — search and type applied, status and
    # deadline not — because each counter is a link that sets exactly one of
    # those two filters. Counted after them, a number would describe a list
    # the click does not open.
    kpi_base = acts
    if status:
        acts = acts.filter(status_id=status)
    if due == 'overdue':
        acts = acts.filter(due_date__lt=today)
    elif due == 'not_overdue':
        acts = acts.filter(due_date__gte=today)
    has_filters = bool(status or act_type or due or search)
    sort, ordering = _ordering(query_params.get('sort', ''), scope)
    if ordering:
        acts = acts.order_by(*ordering)
    kpis = {
        'total': kpi_base.count(),
        'overdue': kpi_base.filter(due_date__lt=today).count(),
        'created_otk': kpi_base.filter(status__code='CREATED_OTK').count(),
        'ko_review': kpi_base.filter(status__code='KO_REVIEW').count(),
        'to_analysis': kpi_base.filter(status__code='TO_ANALYSIS').count(),
    }

    status_ids = dict(
        ActStatus.objects.filter(code__in=KPI_STATUS_CODES.values()).values_list('code', 'pk')
    )
    kpi_filters = {
        key: str(status_ids.get(code, '')) for key, code in KPI_STATUS_CODES.items()
    }

    statuses = ActStatus.objects.filter(is_active=True).exclude(
        code__in={'ACTIONS_ASSIGNED', 'CLOSED', 'CANCELLED'}
    )
    return {
        # `distinct=True`: the ЗНП search joins the defects table, which would
        # otherwise multiply the count.
        'acts': acts.annotate(defects_total=Count('defects', distinct=True)).prefetch_related('defects'),
        'kpis': kpis,
        'kpi_filters': kpi_filters,
        'sort': sort,
        'tab_counts': _tab_counts(user, active_acts),
        'today': today,
        'has_visible_acts': has_visible_acts,
        'has_filters': has_filters,
        'statuses': statuses,
        'status_options': [{'id': item.pk, 'name': status_label(item)} for item in statuses],
        'stage_labels': ACT_STAGE_LABELS,
        'act_types': Act.Type.choices,
        'selected': {
            'scope': scope,
            'status': status or '',
            'act_type': act_type,
            'due': due,
            'search': search,
            'sort': sort,
        },
        'can_create': can_create_act(user),
        'can_clear_all_acts': can_clear_all_acts(user),
        'scope': scope,
    }


# --------------------------------------------------------------------------
# Detail page building blocks
# --------------------------------------------------------------------------

def build_route_steps(act):
    """Route with each step marked completed / current / future."""
    dates = {
        'CREATED_OTK': act.created_at,
        'KO_REVIEW': act.ko_decision_at,
        'TO_ANALYSIS': act.to_analysis_at,
        'OTK_REVIEW': act.approved_at,
        'ARCHIVED': act.approved_at,
    }
    # Who took each step — the route doubles as the act's «Участники». Read
    # off the act's own fields, written by the services when the step was
    # taken; a step not taken yet names nobody.
    people = {
        'CREATED_OTK': act.created_by,
        'KO_REVIEW': act.ko_decision_by,
        'TO_ANALYSIS': act.to_analysis_by,
        'OTK_REVIEW': act.approved_by,
    }
    status_code = getattr(act.status, 'code', '')
    route = route_definition(uses_combined_to(act))
    current_code = 'OTK_REVIEW' if status_code == 'ACTIONS_ASSIGNED' else status_code
    current_index = next((i for i, (_name, code) in enumerate(route) if code == current_code), 0)
    steps = []
    for index, (name, code) in enumerate(route):
        if index < current_index or (status_code == 'ARCHIVED' and index == current_index):
            state = 'completed'
        elif index == current_index:
            state = 'current'
        else:
            state = 'future'
        steps.append({
            'name': name,
            'date': dates.get(code),
            'person': people.get(code) if state == 'completed' else None,
            'state': state,
        })
    return steps


def get_history_events(act):
    return list(act.history_events.select_related('user', 'from_status', 'to_status'))


def group_history_events(history_events):
    """Group events into local-date buckets, preserving their order."""
    groups = []
    for event in history_events:
        event_date = timezone.localtime(event.created_at).date()
        if not groups or groups[-1]['date'] != event_date:
            groups.append({'date': event_date, 'events': []})
        groups[-1]['events'].append(event)
    return groups


def get_act_comments(act):
    return act.comments.select_related('author')


def related_task_sources():
    """The task sources «Связанные мероприятия» lists, in one place."""
    from tasks.models import Task

    return (
        Task.SourceType.ACT, Task.SourceType.ACT_REJECTION,
        Task.SourceType.ACT_PRINT, Task.SourceType.ACT_JOURNAL,
    )


def attach_archive_tasks(acts, user):
    """One ordered query for the visible page, without task-detail joins."""
    from tasks.permissions import get_readable_tasks_queryset

    by_id = {act.pk: act for act in acts}
    for act in by_id.values():
        act.archive_tasks = []
        act.tasks_done = 0
    tasks = (
        get_readable_tasks_queryset(user)
        .filter(act_id__in=by_id, source_type__in=related_task_sources())
        .exclude(status__code='CANCELLED')
        .filter(Q(status__code='COMPLETED') | Q(status__is_final=False))
        .select_related(None).prefetch_related(None)
        .select_related('status').only('act_id', 'task_text', 'due_date', 'status')
        .order_by('due_date', 'pk')
    )
    for task in tasks:
        act = by_id[task.act_id]
        act.archive_tasks.append(task)
        if task.status.code == 'COMPLETED':
            act.tasks_done += 1


def get_related_tasks(act, user):
    """«Связанные мероприятия» — the real work this act produced.

    `RELATED_TASK_SOURCES`: the corrective-action tasks of the ТО analysis
    (`ACT`) and work from the КО decision — ПДО's replanning
    notice for products prohibited from use (`ACT_REJECTION`), historical printing
    (`ACT_PRINT`) and the journal entry (`ACT_JOURNAL`). Never an `ACT_WORKFLOW`
    row: it is a routing entry for the stage the act waits on, not work, and
    listing it here would turn the section into a second copy of the act's own
    route. The corrective-action blocks of «Анализ ТО» still read `ACT` alone.
    """
    from tasks.permissions import get_readable_tasks_queryset

    return (
        get_readable_tasks_queryset(user)
        .filter(act=act, source_type__in=related_task_sources())
        .select_related('department', 'status', 'root_analysis', 'completed_by')
        .prefetch_related('assignees__user__userprofile')
    )


def _parse_day(value):
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return None
    return day if day.isoformat() == value else None


def _statistics_period(params):
    today = timezone.localdate()
    preset = params.get('period', 'month')
    error = ''
    if 'start' in params or 'end' in params or preset == 'custom':
        preset = 'custom'
        start = _parse_day(params.get('start', ''))
        end = _parse_day(params.get('end', ''))
        if not start or not end:
            error = 'Укажите обе даты периода.'
        elif start > end:
            error = 'Дата начала должна быть не позже даты окончания.'
        elif start.year == 1 or end == date.max:
            error = 'Выберите даты в пределах поддерживаемого диапазона.'
    else:
        if preset not in ('month', 'quarter', 'year'):
            preset = 'month'
        month = {'year': 1, 'quarter': (today.month - 1) // 3 * 3 + 1, 'month': today.month}
        start = today.replace(month=month[preset], day=1)
        end = today
    return {'start': start, 'end': end, 'preset': preset, 'error': error}


def _workshop_statistics(created):
    # A legacy act may span several workshops or have no defects at all.
    by_workshop = created.order_by().annotate(shop=Coalesce('defects__workshop', Value('')))
    counts = {
        row['shop']: row['act_count']
        for row in by_workshop.values('shop').annotate(act_count=Count('pk', distinct=True))
    }
    groups = dict(ActDefect.Workshop.choices)
    for code in sorted(counts):
        groups.setdefault(code, code or 'Цех не указан')
    shops = {
        code: {'label': label, 'act_count': counts.get(code, 0), 'defect_count': 0, 'defects': []}
        for code, label in groups.items()
    }
    defects = (
        ActDefect.objects.filter(act__in=created)
        .values('workshop', 'defect_type_id', 'defect_type__name')
        .annotate(total=Count('pk'))
        .order_by('-total', 'defect_type__name', 'defect_type_id')
    )
    totals = {}
    for row in defects:
        shop = shops[row['workshop']]
        shop['defect_count'] += row['total']
        shop['defects'].append({'label': row['defect_type__name'], 'count': row['total']})
        item = totals.setdefault(row['defect_type_id'], {'label': row['defect_type__name'], 'count': 0})
        item['count'] += row['total']
    top = sorted(totals.values(), key=lambda item: (-item['count'], item['label']))[:10]
    return list(shops.values()), top


_DECISION = ActHistoryEvent.EventType.KO_DECISION_APPLIED
_ANALYSIS = ActHistoryEvent.EventType.TO_ANALYSIS_APPLIED
_MAX_POINTS = 32


def _date_range(start, end, field='created_at'):
    return {
        f'{field}__gte': timezone.make_aware(datetime.combine(start, time.min)),
        f'{field}__lt': timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min)),
    }


def _day_label(day):
    return f'{day.day:02}.{day.month:02}.{day.year:04}'


def _previous_period(start, end, visible, events):
    length = (end - start).days + 1
    # Keep local midnight representable after conversion to UTC.
    if (start - date(2, 1, 1)).days < length:
        return None
    first = start - timedelta(days=length)
    last = start - timedelta(days=1)
    dates = _date_range(first, last)
    return {
        'start': _day_label(first),
        'end': _day_label(last),
        'created': visible.filter(**dates).count(),
        **events.filter(**dates).aggregate(
            decisions=Count('pk', filter=Q(event_type=_DECISION)),
            analyses=Count('pk', filter=Q(event_type=_ANALYSIS)),
        ),
    }


def _distribution(created):
    # Collapse each act to one bucket before counting, even when the same
    # workshop has several defects. Blank values cannot identify another shop.
    code = (
        ActDefect.objects.filter(act_id=OuterRef('pk')).exclude(workshop='')
        .order_by().values('act_id').annotate(n=Count('workshop', distinct=True))
        .annotate(bucket=Case(When(n__gt=1, then=Value('MULTIPLE')), default=Min('workshop')))
        .values('bucket')
    )
    counts = dict(
        created.order_by().values_list(Coalesce(Subquery(code), Value(''))).annotate(total=Count('pk'))
    )
    labels = dict(ActDefect.Workshop.choices)
    labels.update({'MULTIPLE': 'Несколько цехов', '': 'Цех не указан'})
    return [
        {'label': labels.get(key, key), 'count': counts[key]}
        for key in [*labels, *sorted(counts.keys() - labels.keys())] if key in counts
    ]


def _intervals(start, end):
    days = (end - start).days + 1
    if days <= _MAX_POINTS:
        return 'day', 'день', 1
    if days + start.weekday() <= 7 * _MAX_POINTS:
        return 'week', 'неделя', 1
    if (end.year - start.year) * 12 + end.month - start.month < _MAX_POINTS:
        return 'month', 'месяц', 1
    return 'year', 'год', (end.year - start.year) // _MAX_POINTS + 1


def _interval_end(day, unit, years):
    if unit == 'day':
        return day
    if unit == 'week':
        return day + timedelta(days=min(6 - day.weekday(), (date.max - day).days))
    if unit == 'month':
        return day.replace(day=monthrange(day.year, day.month)[1])
    return date(min(day.year + years - 1, 9999), 12, 31)


def _interval_label(first, last, unit):
    if first == last:
        return _day_label(first)
    if unit == 'month' and first.day == 1 and last.day == monthrange(last.year, last.month)[1]:
        return f'{first.month:02}.{first.year:04}'
    if unit == 'year' and first.month == first.day == 1 and (last.month, last.day) == (12, 31):
        return f'{first.year:04}' if first.year == last.year else f'{first.year:04}–{last.year:04}'
    return f'{_day_label(first)}–{_day_label(last)}'


def _timeline(start, end, created, events):
    # Truncate in the active timezone in SQL. Only the two grouped result sets
    # reach Python, independent of the number of acts, events and empty bins.
    unit, label, years = _intervals(start, end)
    bucket = Trunc('created_at', unit, output_field=DateField())
    acts = created.order_by().values(day=bucket).annotate(total=Count('pk'))
    actions = events.order_by().values(day=bucket).annotate(
        decisions=Count('pk', filter=Q(event_type=_DECISION)),
        analyses=Count('pk', filter=Q(event_type=_ANALYSIS)),
    )
    points = []
    first = start
    while first <= end:
        last = min(end, _interval_end(first, unit, years))
        points.append({'label': _interval_label(first, last, unit), 'created': 0, 'analyses': 0, 'decisions': 0})
        first = last + timedelta(days=1)

    def index(day):
        if unit == 'day':
            return (day - start).days
        if unit == 'week':
            return ((day - start).days + start.weekday()) // 7
        if unit == 'month':
            return (day.year - start.year) * 12 + day.month - start.month
        return (day.year - start.year) // years

    for row in acts:
        points[index(row['day'])]['created'] += row['total']
    for row in actions:
        point = points[index(row['day'])]
        point['decisions'] += row['decisions']
        point['analyses'] += row['analyses']
    return points, label


def _product_statistics(visible, start, end, params):
    """Count current defect decisions, never the first decision copied to Act.

    A return to ОТК leaves decisions in place until the next round starts.
    Completed pre-round records can still have matching zeroes (migration 0030).
    """
    decision = Act.KoDecision
    rework = (decision.ALLOW_WITH_REWORK, decision.ALLOW_NO_DEVIATION_REWORK)
    passed = Q(ko_decision__in=(*rework, decision.ALLOW_NO_REWORK, decision.ALLOW))
    rejected = Q(ko_decision__in=(decision.PROHIBIT_USE, decision.REJECT))
    shops = dict(ActDefect.Workshop.choices)
    shop = params.get('workshop', '')
    if shop not in shops:
        shop = ''
    rows = (
        ActDefect.objects.filter(
            passed | rejected, act__in=visible, ko_round=F('act__ko_round'),
            **_date_range(start, end, 'ko_decision_at'),
        )
        .exclude(act__status__code='CREATED_OTK')
        .exclude(act__status__code='KO_REVIEW', ko_round=0)
        .order_by()
    )
    if shop:
        rows = rows.filter(workshop=shop)
    quantities = {
        'passed': Sum('nonconforming_quantity', filter=passed),
        'rejected': Sum('nonconforming_quantity', filter=rejected),
        'missing': Count('pk', filter=Q(nonconforming_quantity__isnull=True)),
    }
    summary = rows.aggregate(
        **quantities,
        acts=Count('act_id', distinct=True),
        passed_acts=Count('act_id', distinct=True, filter=passed),
        rejected_acts=Count('act_id', distinct=True, filter=rejected),
        rework=Sum('nonconforming_quantity', filter=Q(ko_decision__in=rework)),
    )
    # No decisions of a kind means zero. Decisions with no known quantities
    # keep NULL so the interface can distinguish unknown quantities from zero.
    total = (summary['passed'] or 0) + (summary['rejected'] or 0)
    if summary['acts'] and summary['passed'] is None and summary['rejected'] is None:
        total = None
    for key in ('passed', 'rejected'):
        if not summary[key + '_acts']:
            summary[key] = 0
    if total:
        # Round once in tenths of a percent so the displayed pair adds to 100.
        passed_units = summary['passed'] or 0
        tenths = (passed_units * 1000 + total // 2) // total
        for key, share in (('passed', tenths), ('rejected', 1000 - tenths)):
            units = summary[key]
            if units is None:
                continue
            if 0 < units * 1000 < total:
                summary[key + '_share'] = '<0,1'
            elif 0 < (total - units) * 1000 < total:
                summary[key + '_share'] = '>99,9'
            else:
                summary[key + '_share'] = share / 10
    summary.update(total=total, shops=shops, shop=shop)

    # Restrict the breakdown only. Headline totals remain available for comparison.
    outcomes = {'all': passed | rejected, 'passed': passed, 'rejected': rejected}
    outcome = params.get('outcome')
    if outcome in outcomes:
        grouped = (
            rows.filter(outcomes[outcome]).values('act_id', 'act__number', 'act__nomenclature')
            .annotate(**quantities, latest=Max('ko_decision_at'),
                      first_shop=Min('workshop'), last_shop=Max('workshop'))
            .order_by('-latest', '-act_id')
        )
        page = Paginator(grouped, 10).get_page(params.get('page'))
        for row in page:
            code = row['first_shop']
            row['shop'] = (shops.get(code, code or 'Не указан') if code == row['last_shop']
                           else 'Несколько цехов')
        summary.update(outcome=outcome, page=page)
    return summary


def build_act_statistics_state(user, params):
    period = _statistics_period(params)
    state = {
        'scope': 'statistics',
        'tab_counts': _tab_counts(user, get_visible_acts_for_user(user)),
        'can_create': can_create_act(user),
        'period': period,
        'stats': {},
    }
    if period['error']:
        return state
    start, end = period['start'], period['end']
    visible = get_all_visible_acts_queryset(user)
    # Decisions (including РЛ) are recorded per defect, analyses per submission.
    # An older act can have new events, including a second round after a return.
    events = ActHistoryEvent.objects.filter(act__in=visible, event_type__in=(_DECISION, _ANALYSIS))
    dates = _date_range(start, end)
    created = visible.filter(**dates)
    current_events = events.filter(**dates)
    shops, top = _workshop_statistics(created)
    points, unit = _timeline(start, end, created, current_events)
    state['stats'] = {
        'created': sum(point['created'] for point in points),
        'workshops': shops,
        'products': _product_statistics(visible, start, end, params),
        **current_events.aggregate(
            decisions=Count('pk', filter=Q(event_type=_DECISION)),
            decided_acts=Count('act_id', distinct=True, filter=Q(event_type=_DECISION)),
            analyses=Count('pk', filter=Q(event_type=_ANALYSIS)),
            analysed_acts=Count('act_id', distinct=True, filter=Q(event_type=_ANALYSIS)),
        ),
        'charts': {
            'points': points,
            'unit': unit,
            'distribution': _distribution(created),
            'top_defects': top,
            'previous': _previous_period(start, end, visible, events),
        },
    }
    return state
