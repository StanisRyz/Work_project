"""Employee guide. Every screen is rendered from synthetic, static material."""

from collections import defaultdict
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.urls import resolve, reverse
from django.views.decorators.http import require_safe

from dashboard.sections import QUICK_ACCESS_SECTIONS

from .guide_catalog import (
    PROFILE_ROLES, ROLES, START, WORK, WORK_ROLES, catalog, matches_search, search_words,
)


def _filters(request):
    query = request.GET.get('q', '').strip()[:100]
    role = request.GET.get('role', '')
    work = request.GET.get('work', '')
    return {
        'q': query,
        'role': role if role in ROLES else '',
        'work': work if work in WORK else '',
    }


def _query(filters, **extra):
    params = {key: value for key, value in {**filters, **extra}.items() if value}
    return f'?{urlencode(params)}' if params else ''


@login_required
@require_safe
def guide_index(request):
    filters = _filters(request)
    query, role, work = filters['q'], filters['role'], filters['work']
    words = search_words(query)
    filtered = any(filters.values())
    scenarios = catalog()
    groups = defaultdict(list)
    for scenario in scenarios.values():
        if scenario['slug'] == START and not filtered:
            continue
        if (
            (not role or role in scenario['roles'] or scenario.get('common'))
            and (not work or work == scenario['work'])
            and matches_search(scenario, words)
        ):
            groups[scenario['work']].append(scenario)
    return render(request, 'guide/index.html', {
        'active_page': 'guide', 'header_title': 'Пособие',
        'query': query, 'role': role, 'work': work, 'filtered': filtered,
        'profile_roles': PROFILE_ROLES.items(), 'work_roles': WORK_ROLES.items(),
        'works': WORK.items(), 'filter_query': _query(filters),
        'start': scenarios[START],
        'result_count': sum(map(len, groups.values())),
        'groups': [(code, name, groups[code]) for code, name in WORK.items() if code in groups],
    })


@login_required
@require_safe
def guide_basics(request):
    return render(request, 'guide/basics.html', {
        'active_page': 'guide', 'header_title': 'Пособие',
        'start': catalog()[START], 'filter_query': _query(_filters(request)),
    })


def _can_open_work_section(request, route):
    for section in QUICK_ACCESS_SECTIONS:
        if section['url_name'] == route:
            return section['is_visible'](request.user)
    if route in {'dashboard:home', 'notifications:list'}:
        return True
    if route.startswith('admin:'):
        target = resolve(reverse(route)).func
        model_admin = getattr(target, 'model_admin', None)
        if model_admin is not None:
            return (
                model_admin.admin_site.has_permission(request)
                and model_admin.has_view_or_change_permission(request)
            )
        site = getattr(target, 'admin_site', None)
        return bool(site and site.has_permission(request))
    return False


@login_required
@require_safe
def guide_scenario(request, slug):
    scenarios = catalog()
    scenario = scenarios.get(slug)
    if scenario is None:
        raise Http404
    filters = _filters(request)
    live = scenario.get('live')
    return render(request, 'guide/scenario.html', {
        'active_page': 'guide', 'header_title': 'Пособие', 'scenario': scenario,
        'related': [scenarios[key] for key in scenario.get('related', ())],
        'text_mode': request.GET.get('mode') == 'text' or not scenario['has_frames'],
        'filter_query': _query(filters), 'text_query': _query(filters, mode='text'),
        'show_work_section_link': bool(live and _can_open_work_section(request, live['url'])),
    })
