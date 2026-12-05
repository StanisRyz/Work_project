"""Dashboard and quick search views."""

from datetime import timedelta
from itertools import groupby

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from ecosystem.templatetags.registry import plural_ru

from .search import MIN_LENGTH, quick_search
from .sections import get_quick_access_sections
from .selectors import NO_SCRIPT_LIMIT, get_my_active_tasks


@login_required
def dashboard_home(request):
    today = timezone.localdate()
    week_end = today + timedelta(days=6 - today.weekday())
    period = request.GET.get('period', 'all')
    if period not in ('today', 'week'):
        period = 'all'
    rows, total = get_my_active_tasks(
        request.user, due_from=today if period != 'all' else None,
        due_until={'today': today, 'week': week_end}.get(period),
    )

    def deadline_group(row):
        due = row['task'].due_date
        if due < today:
            return 'overdue', 'Просрочено'
        if due == today:
            return 'today', 'Сегодня'
        if due <= week_end:
            return 'week', 'На этой неделе'
        return 'later', 'Позже'

    for index, row in enumerate(rows):
        row['initially_visible'] = index < NO_SCRIPT_LIMIT
    remaining = max(0, total - NO_SCRIPT_LIMIT)
    groups = [(key, label, list(items)) for (key, label), items in groupby(rows, deadline_group)]
    return render(request, 'dashboard/home.html', {
        'active_page': 'dashboard',
        'header_title': 'Главная',
        'quick_access_sections': get_quick_access_sections(request.user),
        'task_groups': groups,
        'period': period,
        'task_total': total,
        'remaining': remaining,
        'task_noun': plural_ru(remaining, 'задача', 'задачи', 'задач'),
        'today': today,
        'yesterday': today - timedelta(days=1),
        'tomorrow': today + timedelta(days=1),
    })


@login_required
def search(request):
    """The topbar box's results page; a single hit opens directly.

    Every group comes from the owning module's readable queryset
    (`dashboard/search.py`), so nothing is found here that the same user could
    not open by clicking through its section.
    """
    term = request.GET.get('q', '').strip()
    groups = quick_search(request.user, term)
    hits = [hit for _label, group in groups for hit in group]
    if len(hits) == 1:
        return redirect(hits[0].url)
    return render(request, 'dashboard/search.html', {
        'active_page': 'search',
        'header_title': 'Поиск',
        'term': term,
        'groups': groups,
        'too_short': 0 < len(term) < MIN_LENGTH,
    })
