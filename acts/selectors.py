"""Shared read-side state for the acts registry and the act detail page.

Both the full page and every live fragment go through these helpers, so a
refreshed block can never disagree with what a reload would render, and act
visibility is always decided by `acts.permissions`, never by the browser.
"""

from django.db.models import Count, Q
from django.utils import timezone

from references.models import ActStatus

from .models import Act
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
        'tab_counts': {
            'my': active_acts.exclude(status__code='ARCHIVED').count(),
            'all': get_all_visible_acts_queryset(user).exclude(status__code='ARCHIVED').count(),
            'archive': get_archived_acts_queryset(user).count(),
        },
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

    return (Task.SourceType.ACT, Task.SourceType.ACT_REJECTION, Task.SourceType.ACT_PRINT)


def get_related_tasks(act, user):
    """«Связанные мероприятия» — the real work this act produced.

    `RELATED_TASK_SOURCES`: the corrective-action tasks of the ТО analysis
    (`ACT`) and the two tasks the КО decision creates — ПДО's replanning
    notice for products prohibited from use (`ACT_REJECTION`) and «Распечатать
    акт и передать контроллерам ОТК» (`ACT_PRINT`). Never an `ACT_WORKFLOW`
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
