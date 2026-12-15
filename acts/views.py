import re

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.db.models import F
from django.forms.utils import ErrorList
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from accounts.models import Department, UserProfile
from ecosystem.logging_utils import log_event
from ecosystem.xlsx import xlsx_response
from realtime.auth import realtime_login_required
from realtime.emitters import emit_act_created
from realtime.fragments import LIVE_REVISION_PLACEHOLDER, content_revision

from . import quality_impact, routing, stages, workshops
from .forms import (
    ActAttachmentForm,
    ActCloseForm,
    ActCommentForm,
    ActCreateForm,
    ActDefectFormSet,
    ActDefectEditFormSet,
    ActDefectKoDecisionFormSet,
    act_edit_source_version,
    KoDecisionForm,
    ReturnToOtkForm,
    ToAnalysisStructureForm,
)
from .models import Act, ActAttachment, ActHistoryEvent, calculate_act_due_date, get_act_status
from .print_form import build_act_print_form
from .permissions import (
    WORKSHOP_KO_ROLES,
    decidable_defects,
    is_decided_this_round,
)
from .permissions import can_add_attachment, can_clear_all_acts, can_close_act, can_contribute_to_act, can_create_act, can_delete_attachment, can_download_attachment, can_edit_act, can_view_act
from .selectors import (
    build_act_list_state,
    build_act_statistics_state,
    build_route_steps,
    route_definition,
    get_act_comments,
    get_history_events,
    attach_archive_tasks,
    get_related_tasks,
    group_history_events,
)
from .services import (
    ActWorkflowError,
    attachment_logger,
    add_act_comment,
    add_act_attachment,
    add_act_history_event,
    apply_ko_decision,
    apply_structured_to_analysis,
    close_act,
    clear_all_acts,
    delete_act_attachment,
    format_file_size,
    get_available_act_actions,
    get_visible_acts_for_user,
    lock_act_for_update,
    return_to_otk,
    return_to_ko,
    return_to_to,
    approve_act,
    send_to_ko,
)
from .workshops import client_config as workshop_client_config
from .workshops import get_profile as get_workshop_profile


def _act_registry_page(state, params, user):
    """Paginate authorized results only. Export uses the complete filtered queryset."""
    acts = state['acts'] if state['sort'] else state['acts'].order_by('-created_at', '-pk')
    page = Paginator(acts, 30).get_page(params.get('page'))
    grouped = params.get('layout') == 'stage' or (
        not state['sort'] and params.get('layout') != 'flat'
    )
    if state['scope'] == 'archive':
        attach_archive_tasks(page.object_list, user)
    groups = {}
    for act in page:
        act.preview_route = build_route_steps(act)
        label = (act.status_id, act.workflow_status_label) if grouped else (None, '')
        groups.setdefault(label, []).append(act)
    return {**state, 'acts': page.object_list, 'act_page': page,
            'archive_tasks_enabled': state['scope'] == 'archive',
            'flat_archive_tasks': state['scope'] == 'archive' and not grouped,
            'act_groups': groups, 'grouped_by_stage': grouped}


@login_required
def act_list(request):
    state = build_act_list_state(request.user, request.GET)
    if request.GET.get('export') == 'xlsx':
        return _export_act_registry(state)
    return render(request, 'acts/list.html', {
        'active_page': 'acts', 'header_title': 'Акты', **_act_registry_page(state, request.GET, request.user),
    })


@login_required
@require_GET
def act_statistics(request):
    return render(request, 'acts/statistics.html', {
        'active_page': 'acts',
        'header_title': 'Акты',
        **build_act_statistics_state(request.user, request.GET),
    })


def _export_act_registry(state):
    """The registry exactly as the page shows it — tab, filters, search, order."""
    archive = state['scope'] == 'archive'
    rows = [
        [
            act.number or 'б/н',
            timezone.localtime(act.approved_at).date() if archive and act.approved_at else (
                None if archive else timezone.localtime(act.created_at).date()
            ),
            act.get_act_type_display(),
            act.customer,
            act.nomenclature,
            act.workflow_status_label if act.status_id else '',
            act.due_date,
        ]
        for act in state['acts'].select_related('status')
    ]
    return xlsx_response(
        'acts', 'Акты',
        ['Номер', 'Дата архивации' if archive else 'Дата создания', 'Тип', 'Заказчик',
         'Наименование продукции', 'Статус', 'Срок'],
        rows,
    )


@realtime_login_required
@require_GET
def act_list_fragment(request):
    """Current registry KPIs and results for the live client.

    Same builder, same partials and the same query parameters as the full page.
    The scope and every filter are re-evaluated server-side for `request.user`;
    no user parameter is accepted and a GET never changes anything.
    """
    state = _act_registry_page(build_act_list_state(request.user, request.GET), request.GET, request.user)
    return _fragment_response(
        {
            'kpis_html': render_to_string(
                'acts/includes/registry_kpis.html', state, request=request
            ),
            'results_html': render_to_string(
                'acts/includes/registry_results.html', state, request=request
            ),
            'act_ids': [act.pk for act in state['acts']],
        }
    )


def _fragment_response(payload):
    """JSON fragment response: never cached, always scoped to the session."""
    response = JsonResponse({**payload, 'generated_at': timezone.now().isoformat()})
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, private'
    response['Vary'] = 'Cookie'
    return response


def _get_live_act(request, pk):
    """Re-load the act and re-check visibility for every live fragment.

    A user who has lost access gets a plain 404 with no object data at all —
    not a hint that the act exists.
    """
    act = _get_act_for_detail(pk)
    if not can_view_act(act, request.user):
        raise Http404('No Act matches the given query.')
    return act


@realtime_login_required
@require_GET
def act_live_summary_fragment(request, pk):
    act = _get_live_act(request, pk)
    # One read, two containers: the heading (number and status) and, with
    # `?part=side`, the side panel's facts and route. They are separate
    # containers because «Обсуждение» shares the panel's column and must not
    # sit inside anything a refresh replaces.
    template = (
        'acts/includes/live_side.html'
        if request.GET.get('part') == 'side'
        else 'acts/includes/live_summary.html'
    )
    return _fragment_response(
        {
            'html': render_to_string(
                template,
                {'act': act, 'route_steps': build_route_steps(act)},
                request=request,
            ),
            'status_code': act.status.code,
        }
    )


@realtime_login_required
@require_GET
def act_history_fragment(request, pk):
    act = _get_live_act(request, pk)
    history_events = get_history_events(act)
    return _fragment_response(
        {
            # The whole timeline, exactly as the detail page renders it: the
            # client replaces the contents of `[data-live-act-history]`, so the
            # card, the «История акта» heading and the «Все события» control
            # must come from the same partial or they vanish on the first
            # refresh.
            'html': render_to_string(
                'acts/includes/history_timeline.html',
                {'act': act, 'history_groups': group_history_events(history_events),
                 'combined_to': workshops.uses_combined_to(act)},
                request=request,
            )
        }
    )


@realtime_login_required
@require_GET
def act_comments_fragment(request, pk):
    act = _get_live_act(request, pk)
    return _fragment_response(
        {
            # The list only: the new-comment textarea is never part of this
            # partial, so a refresh cannot discard what the user is typing.
            'html': render_to_string(
                'acts/includes/comments_list.html',
                {'act': act, 'comments': get_act_comments(act)},
                request=request,
            )
        }
    )


@realtime_login_required
@require_GET
def act_work_fragment(request, pk):
    """The «Проработка» tab, rebuilt by the very same context builder.

    Forms, read-only data and the available workflow actions all come from
    `_get_act_detail_context`, so no permission or workflow logic is duplicated
    here and the fragment can never offer an action the page would not.
    """
    act = _get_live_act(request, pk)
    context = _get_act_detail_context(act, request.user, detail_tab='work')
    html = render_to_string(WORK_TEMPLATE, context, request=request)
    return _fragment_response(
        {
            'html': html,
            # Compared by the client with the fingerprint the page was
            # rendered with: an unchanged block is neither replaced nor
            # reported as a conflict.
            'revision': content_revision(html),
            'status_code': act.status.code,
        }
    )


@realtime_login_required
@require_GET
def act_activities_fragment(request, pk):
    act = _get_live_act(request, pk)
    return _fragment_response(
        {
            'html': render_to_string(
                'acts/includes/activities_content.html',
                {'act': act, 'related_tasks': get_related_tasks(act, request.user)},
                request=request,
            )
        }
    )


@login_required
def act_clear_all(request):
    if not can_clear_all_acts(request.user):
        raise Http404('No Act matches the given query.')
    if request.method != 'POST':
        messages.error(request, 'Очистка актов требует подтверждённого действия.')
        return redirect('acts:list')

    deleted_count = clear_all_acts()
    messages.success(request, f'Удалено актов: {deleted_count}.')
    return redirect('acts:list')


def _act_form_route_context():
    return {'route_names': [name for name, _code in route_definition()]}


@login_required
def act_create(request):
    if not can_create_act(request.user):
        messages.error(request, 'Недостаточно прав для создания акта.')
        return redirect('acts:list')

    if request.method == 'POST':
        form = ActCreateForm(request.POST)
        defect_formset = ActDefectFormSet(request.POST)
        if form.is_valid() and defect_formset.is_valid():
            act = form.save(commit=False)
            act.created_by = request.user
            defect_forms = [
                defect_form
                for defect_form in defect_formset.forms
                if defect_form.cleaned_data and not defect_form.cleaned_data.get('DELETE', False)
            ]
            # The review deadline is the act's own: creation date plus three
            # working days. `created_at` is `auto_now_add` and unknown until
            # the row is written, so the same local date the row will record
            # is used here — never a defect's detection date.
            act.due_date = calculate_act_due_date()
            try:
                with transaction.atomic():
                    act.status = get_act_status('CREATED_OTK')
                    act.save()
                    defect_formset.instance = act
                    defect_formset.save()
                    add_act_history_event(
                        act,
                        request.user,
                        ActHistoryEvent.EventType.CREATED,
                        'Акт создан пользователем.',
                        to_status=act.status,
                    )
                    # Inside the atomic block: a rollback or a failed
                    # validation therefore publishes nothing.
                    emit_act_created(act)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                messages.success(request, 'Акт создан.')
                return redirect('acts:detail', pk=act.pk)
        else:
            messages.error(request, 'Проверьте данные формы создания акта.')
    else:
        form = ActCreateForm()
        defect_formset = ActDefectFormSet()

    return render(
        request,
        'acts/form.html',
        {
            'active_page': 'acts',
            'header_title': 'Создание акта',
            'form': form,
            'defect_formset': defect_formset,
            'workshop_profiles': workshop_client_config(),
            # The form's «Сводка»: what the new act will be. The deadline is
            # the one rule, computed here — never restated in the browser.
            'today': timezone.localdate(),
            'planned_due_date': calculate_act_due_date(),
            **_act_form_route_context(),
        },
    )


@login_required
def act_detail(request, pk):
    act = _get_act_for_detail(pk)
    if not can_view_act(act, request.user):
        raise Http404('No Act matches the given query.')
    context = _get_act_detail_context(act, request.user, detail_tab=_get_detail_tab(request.GET.get('tab')))
    return _render_act_detail(request, act, context)


@login_required
@never_cache
def act_edit(request, pk):
    act = _get_act_for_detail(pk)
    if not can_view_act(act, request.user) or not can_edit_act(act, request.user):
        raise Http404('No Act matches the given query.')

    edit_conflict = False
    if request.method == 'POST':
        source_version = request.POST.get('source_version', '')
        if not re.fullmatch(r'[0-9a-f]{64}', source_version):
            source_version = ''
        try:
            with transaction.atomic():
                if connection.vendor == 'sqlite':
                    # SQLite ignores SELECT FOR UPDATE. Reserve its writer lock
                    # before reading so a simultaneous submit waits here,
                    # instead of trying to upgrade an old read transaction.
                    Act.objects.filter(pk=act.pk).update(updated_at=F('updated_at'))
                act = lock_act_for_update(act)
                # The entry guard may have cached the profile and substitutions
                # before this request waited for the act lock.
                editor = User.objects.select_related('userprofile').filter(
                    pk=request.user.pk, is_active=True,
                ).first()
                if editor is None or not can_view_act(act, editor):
                    raise Http404('No Act matches the given query.')
                if not can_edit_act(act, editor):
                    raise ActWorkflowError(
                        'Этап акта или права доступа изменились, редактирование недоступно.'
                    )
                form = ActCreateForm(request.POST, instance=act)
                defect_formset = ActDefectEditFormSet(request.POST, instance=act)
                edit_conflict = not constant_time_compare(
                    source_version, act_edit_source_version(act, defect_formset.get_queryset()),
                )
                valid = not edit_conflict and form.is_valid() and defect_formset.is_valid()
                if valid:
                    edited_act = form.save(commit=False)
                    defect_formset.save()
                    # Save only the editor's fields. The due date is set once
                    # on creation and the workflow owns the remaining fields.
                    edited_act.save(update_fields=['number', *form.Meta.fields, 'updated_at'])
                    add_act_history_event(
                        edited_act,
                        editor,
                        ActHistoryEvent.EventType.ACT_EDITED,
                        'Акт отредактирован до передачи в КО.',
                    )
                else:
                    transaction.set_rollback(True)
        except Act.DoesNotExist as exc:
            raise Http404('No Act matches the given query.') from exc
        except ActWorkflowError as exc:
            messages.error(request, str(exc))
            return _redirect_to_detail_tab(act, 'work')
        if valid:
            messages.success(request, 'Акт сохранён.')
            return _redirect_to_detail_tab(act, 'work')
        if not edit_conflict:
            messages.error(request, 'Проверьте данные формы редактирования акта.')
    else:
        form = ActCreateForm(instance=act)
        defect_formset = ActDefectEditFormSet(instance=act)
        source_version = act_edit_source_version(act, defect_formset.get_queryset())

    return render(
        request,
        'acts/form.html',
        {
            'active_page': 'acts',
            'header_title': f'Редактирование акта {act.number}',
            'form': form,
            'defect_formset': defect_formset,
            'workshop_profiles': workshop_client_config(),
            'act': act,
            'is_edit': True,
            'edit_conflict': edit_conflict,
            'source_version': source_version,
            **_act_form_route_context(),
        },
        status=409 if edit_conflict else 200,
    )


@login_required
def act_add_comment(request, pk):
    act = get_object_or_404(
        Act.objects.select_related(
            'created_by',
            'priority',
            'status',
            'ko_decision_by',
            'to_analysis_by',
        ),
        pk=pk,
    )
    if not can_contribute_to_act(act, request.user):
        raise Http404('No Act matches the given query.')
    if request.method != 'POST':
        messages.error(request, 'Комментарий можно добавить только из формы на странице акта.')
        return _redirect_to_detail_tab(act, 'work')

    # «Обсуждение» stands beside every tab, so the reader comes back to the
    # tab the comment was written on; an unknown value is «Проработка».
    tab = _get_detail_tab(request.POST.get('tab'))
    form = ActCommentForm(request.POST)
    if form.is_valid():
        try:
            add_act_comment(act, request.user, form.cleaned_data['text'])
        except ActWorkflowError as exc:
            messages.error(request, str(exc))
            return _redirect_to_detail_tab(act, tab)
        messages.success(request, 'Комментарий добавлен.')
        return _redirect_to_detail_tab(act, tab)

    messages.error(request, 'Проверьте текст комментария.')
    context = _get_act_detail_context(act, request.user, comment_form=form, detail_tab=tab)
    return _render_act_detail(request, act, context)


@login_required
def act_add_attachment(request, pk):
    act = _get_act_for_detail(pk)
    if not can_add_attachment(act, request.user):
        raise Http404('No Act matches the given query.')
    if request.method != 'POST':
        messages.error(request, 'Вложение можно добавить только из формы на странице акта.')
        return redirect('acts:detail', pk=act.pk)

    form = ActAttachmentForm(request.POST, request.FILES)
    if form.is_valid():
        add_act_attachment(
            act,
            request.user,
            form.cleaned_data['file'],
            form.cleaned_data.get('description', ''),
        )
        messages.success(request, 'Вложение добавлено.')
        return _redirect_to_detail_tab(act, 'attachments')

    messages.error(request, 'Проверьте файл вложения.')
    context = _get_act_detail_context(act, request.user, attachment_form=form, detail_tab='attachments')
    return _render_act_detail(request, act, context)


@login_required
def act_download_attachment(request, pk, attachment_id):
    attachment = get_object_or_404(
        ActAttachment.objects.select_related('act', 'act__status', 'act__created_by', 'uploaded_by'),
        pk=attachment_id,
        act_id=pk,
    )
    if not can_download_attachment(attachment, request.user):
        # A refused download of protected production data is worth a line: it
        # is either a stale link or somebody probing. Ids only — never the
        # file's name, its path or its content type.
        log_event(
            attachment_logger,
            'WARNING',
            'attachment.access_denied',
            attachment_id=attachment.pk,
            act_id=attachment.act_id,
            user_id=request.user.pk,
            operation='download',
            outcome='denied',
        )
        raise Http404('No Act matches the given query.')
    if not attachment.file:
        log_event(
            attachment_logger,
            'WARNING',
            'attachment.storage_failed',
            attachment_id=attachment.pk,
            act_id=attachment.act_id,
            user_id=request.user.pk,
            operation='download',
            outcome='missing_file',
        )
        raise Http404('Attachment file is missing.')

    try:
        handle = attachment.file.open('rb')
    except OSError as exc:
        log_event(
            attachment_logger,
            'ERROR',
            'attachment.storage_failed',
            attachment_id=attachment.pk,
            act_id=attachment.act_id,
            user_id=request.user.pk,
            operation='download',
            error_type=type(exc).__name__,
            outcome='failed',
            exc_info=True,
        )
        raise Http404('Attachment file is missing.') from exc

    log_event(
        attachment_logger,
        'INFO',
        'attachment.downloaded',
        attachment_id=attachment.pk,
        act_id=attachment.act_id,
        user_id=request.user.pk,
        size_bytes=attachment.file_size,
        operation='download',
        outcome='ok',
    )
    return FileResponse(
        handle,
        as_attachment=True,
        filename=attachment.original_name,
        content_type=attachment.content_type or 'application/octet-stream',
    )


@login_required
def act_delete_attachment(request, pk, attachment_id):
    attachment = get_object_or_404(
        ActAttachment.objects.select_related('act', 'act__status', 'act__created_by', 'uploaded_by'),
        pk=attachment_id,
        act_id=pk,
    )
    if request.method != 'POST':
        messages.error(request, 'Вложение можно удалить только подтверждённым действием.')
        return redirect('acts:detail', pk=attachment.act_id)
    if not can_view_act(attachment.act, request.user):
        raise Http404('No Act matches the given query.')
    if not can_delete_attachment(attachment, request.user):
        messages.error(request, 'Недостаточно прав для удаления вложения.')
        return redirect('acts:detail', pk=attachment.act_id)

    act_id = attachment.act_id
    try:
        deleted = delete_act_attachment(attachment, request.user)
    except ActWorkflowError as exc:
        messages.error(request, str(exc))
    else:
        if deleted:
            messages.success(request, 'Вложение удалено.')
        else:
            messages.info(request, 'Вложение уже удалено.')
    return redirect('acts:detail', pk=act_id)


@login_required
def act_close(request, pk):
    act = _get_act_for_detail(pk)
    if not can_view_act(act, request.user):
        raise Http404('No Act matches the given query.')
    if not can_close_act(act, request.user):
        messages.error(request, 'Закрытие этого акта недоступно.')
        return redirect('acts:detail', pk=act.pk)

    if request.method == 'POST':
        form = ActCloseForm(request.POST, instance=act)
        if form.is_valid():
            try:
                act = close_act(act, request.user, form.cleaned_data.get('closing_comment', ''))
            except ActWorkflowError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, 'Акт закрыт.')
                return _redirect_after_transition(act, request.user)
    else:
        form = ActCloseForm(instance=act)

    return render(
        request,
        'acts/close.html',
        {
            'active_page': 'acts',
            'act': act,
            # Defect context comes from the defects themselves, so an act with
            # several workshops shows each of them instead of the first one.
            'defects': list(
                act.defects.select_related('defect_type', 'operation').order_by('created_at', 'pk')
            ),
            'form': form,
        },
    )


@login_required
def act_print(request, pk):
    act = _get_act_for_detail(pk)
    if not can_view_act(act, request.user):
        raise Http404('No Act matches the given query.')

    # The paper form ДП-СМК 07/04.5, one per defect: `acts/print_form.py`
    # builds every box, the template only draws them.
    return render(request, 'acts/print.html', {'act': act, **build_act_print_form(act)})


@login_required
def act_send_to_ko(request, pk):
    act = get_object_or_404(get_visible_acts_for_user(request.user), pk=pk)
    if request.method != 'POST':
        return redirect('acts:detail', pk=act.pk)

    try:
        act = send_to_ko(act, request.user)
    except ActWorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f'Акт передан на этап «{stages.DECISION}».')
    return _redirect_after_transition(act, request.user)


@login_required
def act_ko_decision(request, pk):
    act = get_object_or_404(get_visible_acts_for_user(request.user), pk=pk)
    if request.method != 'POST':
        return _redirect_to_detail_tab(act, 'work')

    if not get_available_act_actions(act, request.user)['ko_decision']:
        messages.error(request, 'Решение для этого акта недоступно.')
        return _redirect_to_detail_tab(act, 'work')

    defects = act.defects.select_related('defect_type')
    if defects.exists():
        # Only the defects this user decides — a workshop КО's own цех.
        formset = ActDefectKoDecisionFormSet(
            request.POST, queryset=_decidable_defects_queryset(act, request.user)
        )
        is_valid = formset.is_valid()
        defect_decisions = [
            (
                form.instance,
                form.cleaned_data['ko_decision'],
                form.cleaned_data['ko_comment'],
                # Уже нормализованный формой набор; сервис нормализует его
                # ещё раз — форма не авторитет, и запрос в обход страницы
                # приходит сюда без неё.
                {name: form.cleaned_data.get(name) for name in quality_impact.FIELDS},
            )
            for form in formset.forms
        ] if is_valid else []
        form = None
    else:
        # Устаревший путь: акт без дефектов. Анализ принадлежит дефекту, и
        # `Act` таких колонок не имеет, поэтому кортеж несёт пустой набор.
        form = KoDecisionForm(request.POST, instance=act)
        is_valid = form.is_valid()
        defect_decisions = [
            (None, form.cleaned_data['ko_decision'], form.cleaned_data['ko_comment'], {})
        ] if is_valid else []
        formset = None
    if is_valid:
        try:
            act = apply_ko_decision(act, request.user, defect_decisions)
        except ActWorkflowError as exc:
            if formset is not None:
                formset._non_form_errors = ErrorList([str(exc)])
            else:
                form.add_error(None, str(exc))
        else:
            if act.status.code == 'KO_REVIEW':
                waiting = describe_pending_ko(act)
                messages.success(
                    request,
                    'Решения по вашим дефектам сохранены. '
                    f'Акт перейдёт на анализ, когда будут готовы остальные решения: {waiting}.',
                )
                if can_view_act(act, request.user):
                    return _redirect_to_detail_tab(act, 'work')
                return redirect('acts:list')
            messages.success(request, 'Решения сохранены. Акт передан на анализ.')
            return _redirect_after_transition(act, request.user)

    context = _get_act_detail_context(
        act, request.user, ko_decision_form=form, ko_decision_formset=formset, detail_tab='work'
    )
    # A rejected submission: the forms carry what the user typed, so the live
    # client must never swap them for the clean server state.
    return _render_act_detail(request, act, context, work_is_bound=True)


def _handle_return_transition(request, pk, apply_return, success_message):
    """Shared POST flow of the three return transitions.

    The confirmation modal is generic and holds no server state, so a rejected
    return reports through `messages` and sends the user back to the work tab
    instead of re-rendering a per-action dialog. Role, status and the mandatory
    comment stay enforced by the form and the service under lock.
    """
    act = get_object_or_404(get_visible_acts_for_user(request.user), pk=pk)
    if request.method != 'POST':
        return _redirect_to_detail_tab(act, 'work')

    form = ReturnToOtkForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Укажите комментарий к возврату.')
        return _redirect_to_detail_tab(act, 'work')

    try:
        act = apply_return(act, request.user, form.cleaned_data['comment'])
    except ActWorkflowError as exc:
        messages.error(request, str(exc))
        return _redirect_to_detail_tab(act, 'work')

    messages.success(request, success_message)
    return _redirect_after_transition(act, request.user)


@login_required
def act_return_to_otk(request, pk):
    return _handle_return_transition(
        request, pk, return_to_otk, 'Акт возвращён в ОТК на доработку.'
    )


@login_required
def act_to_analysis(request, pk):
    act = get_object_or_404(get_visible_acts_for_user(request.user), pk=pk)
    if request.method != 'POST':
        return _redirect_to_detail_tab(act, 'work')

    form = ToAnalysisStructureForm(request.POST)
    combined = workshops.uses_combined_to(act)
    decisions_formset = ActDefectKoDecisionFormSet(
        request.POST, queryset=_decidable_defects_queryset(act, request.user)
    ) if combined else None
    analysis_valid = form.is_valid()
    decisions_valid = decisions_formset.is_valid() if decisions_formset is not None else True
    if request.POST.get('action') != 'send_to_otk':
        form.non_field_errors.append('Выберите действие для анализа.')
    elif analysis_valid and decisions_valid:
        try:
            decisions = [
                (row.instance, row.cleaned_data['ko_decision'], row.cleaned_data['ko_comment'],
                 {name: row.cleaned_data.get(name) for name in quality_impact.FIELDS})
                for row in decisions_formset.forms
            ] if decisions_formset is not None else None
            act = apply_structured_to_analysis(
                act, request.user, form.analysis_data, defect_decisions=decisions,
            )
        except ActWorkflowError as exc:
            form.non_field_errors.append(str(exc))
        else:
            messages.success(request, 'Решения и анализ сохранены.' if combined else 'Анализ сохранён.')
            return _redirect_after_transition(act, request.user)

    context = _get_act_detail_context(
        act, request.user, detail_tab='work', to_analysis_form=form,
        ko_decision_formset=decisions_formset,
    )
    return _render_act_detail(request, act, context, work_is_bound=True)


@login_required
def act_return_to_ko(request, pk):
    return _handle_return_transition(
        request, pk, return_to_ko, 'Акт возвращён на решение.'
    )


@login_required
def act_return_to_to(request, pk):
    return _handle_return_transition(
        request, pk, return_to_to, 'Акт возвращён на доработку.'
    )


@login_required
def act_approve(request, pk):
    act = get_object_or_404(get_visible_acts_for_user(request.user), pk=pk)
    if request.method != 'POST':
        return _redirect_to_detail_tab(act, 'work')
    try:
        act = approve_act(act, request.user)
    except ActWorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, 'Акт утверждён и перемещён в архив.')
    return _redirect_after_transition(act, request.user)


WORK_TEMPLATE = 'acts/includes/work_content.html'


def _render_act_detail(request, act, context, *, work_is_bound=False):
    """The act page, with the fingerprint of its «Проработка» block.

    The live client compares this fingerprint with the one every work fragment
    returns, so a reconnect or a recovery sync that finds the block unchanged
    touches nothing — and in particular never tells somebody filling in the
    form that the act was changed when it was not.

    An ordinary page renders the block once and reuses that markup, so the
    page and the fingerprint cannot disagree. A page re-rendered after a
    rejected submission shows the *bound* forms — what the user typed, with the
    errors — so its fingerprint is taken from a clean render of the same act,
    which is what a fragment would return, and the page is flagged as holding
    unsaved input from the start: a refresh must never replace it.
    """
    if context['detail_tab'] != 'work':
        return render(request, 'acts/detail.html', context)
    if not work_is_bound:
        work_html = render_to_string(WORK_TEMPLATE, context, request=request)
        context['work_html'] = work_html
        context['work_revision'] = content_revision(work_html)
        return render(request, 'acts/detail.html', context)
    # The page itself is rendered first, with a placeholder for the
    # fingerprint, and the clean render second: the page's own forms are the
    # ones the response is about, and they come first wherever the rendered
    # contexts are read back.
    context['work_revision'] = LIVE_REVISION_PLACEHOLDER
    context['work_is_bound'] = True
    response = render(request, 'acts/detail.html', context)
    clean_context = _get_act_detail_context(act, request.user, detail_tab='work')
    revision = content_revision(render_to_string(WORK_TEMPLATE, clean_context, request=request))
    response.content = response.content.replace(
        LIVE_REVISION_PLACEHOLDER.encode(), revision.encode()
    )
    return response


def _redirect_after_transition(act, user):
    if can_contribute_to_act(act, user):
        return redirect('acts:detail', pk=act.pk)
    return redirect('acts:list')


def _get_detail_tab(tab):
    return tab if tab in {'work', 'history', 'attachments', 'activities'} else 'work'


def _redirect_to_detail_tab(act, tab):
    return redirect(f"{reverse('acts:detail', args=[act.pk])}?tab={_get_detail_tab(tab)}")


def _get_act_for_detail(pk):
    return get_object_or_404(
        Act.objects.select_related(
            'created_by',
            'priority',
            'status',
            'ko_decision_by',
            'to_analysis_by',
            'approved_by',
            'closed_by',
        ).prefetch_related('defects__defect_type', 'defects__operation'),
        pk=pk,
    )


def _decidable_defects_queryset(act, user):
    """The defects `user` decides at this act's current stage, for the formset."""
    ids = [defect.pk for defect in decidable_defects(act, user)]
    return act.defects.filter(pk__in=ids).select_related('defect_type').order_by('created_at', 'pk')


# The facts a defect card prints in one line, in this order, under the names
# the act form gives them. Вид, цех, ЗНП stand in the card's heading and the
# description under the line, so they are not repeated here.
DEFECT_CARD_FACTS = (
    ('party_number', 'Номер партии'),
    ('mp_type', 'Тип МП'),
    ('detected_at', 'Дата обнаружения'),
    ('checked_quantity', 'Всего проверено'),
    ('nonconforming_quantity', 'С отклонением'),
)


def _defect_facts(defect, profile):
    """`(label, value)` for every fact the defect's workshop collects.

    A field the workshop does not collect — a ПиР defect has no party and no
    МП type — is left out instead of drawn as «—»: it is not missing data, it
    does not exist. A defect without a workshop (legacy) keeps every field,
    and a missing value there is the neutral «—» as anywhere else.
    """
    facts = []
    for name, label in DEFECT_CARD_FACTS:
        if profile is not None and not profile.applies(name):
            continue
        if name == 'mp_type':
            value = defect.get_mp_type_display()
        elif name == 'detected_at':
            value = defect.detected_at.strftime('%d.%m.%Y') if defect.detected_at else ''
        else:
            value = getattr(defect, name)
        facts.append((label, '—' if value in (None, '') else value))
    return facts


def _defect_decision_rows(defects, ko_forms=(), act=None):
    """Дефекты вместе с решением КО — строки страницы акта.

    `ko_forms` пуст везде, кроме страницы акта в статусе KO_REVIEW. Печатная
    форма (ДП-СМК 07/04.5) строит свои строки сама — `acts/print_form.py`.

    `impact_applies` отделяет «здесь анализа быть не должно» — запрещающее
    решение стирает его — от «анализ не заполняли»: акт, решённый до изм.2,
    должен сказать это прямо, иначе пустой чек-лист прочтётся как сегодняшняя
    недоработка.
    """
    # Paired by defect, not by position: a workshop КО's formset holds only
    # their own defects, so its forms no longer line up with the act's list.
    forms_by_defect = {form.instance.pk: form for form in ko_forms}
    combined = act is not None and workshops.uses_combined_to(act)
    in_review = act is not None and (
        getattr(act.status, 'code', '') == ('TO_ANALYSIS' if combined else 'KO_REVIEW')
    )
    by_workshop = bool(act and (workshops.is_rl_act(act) or routing.routing_for_act(act) is not None))
    rows = []
    for defect in defects:
        # While КО is deciding, a decision from an earlier round is not the
        # answer: the card says whose decision it is waiting for instead.
        pending = in_review and not is_decided_this_round(defect, act)
        profile = get_workshop_profile(defect.workshop)
        rows.append({
            'defect': defect,
            'facts': _defect_facts(defect, profile),
            'shows_description': profile is None or profile.applies('description'),
            'ko_form': forms_by_defect.get(defect.pk),
            'ko_pending_label': decision_owner_label(defect, by_workshop=by_workshop) if pending else '',
            'impact': quality_impact.describe(quality_impact.values_of(defect)),
            'impact_applies': bool(defect.ko_decision)
            and not quality_impact.clears(defect.ko_decision),
        })
    return rows


def ko_role_label_for_defect(defect):
    """«КО МП» for a МП defect; plain «КО» for one without a workshop."""
    role = WORKSHOP_KO_ROLES.get(defect.workshop or '')
    return UserProfile.Role(role).label if role else 'КО'


def decision_owner_label(defect, *, by_workshop):
    if by_workshop:
        return defect.get_workshop_display() if defect.workshop else 'ответственный'
    return ko_role_label_for_defect(defect)


def describe_pending_ko(act):
    """«КО ЦПиР» — whose decisions the act is still waiting for, in order."""
    by_workshop = workshops.is_rl_act(act) or routing.routing_for_act(act) is not None
    labels = []
    for defect in act.defects.all():
        if not is_decided_this_round(defect, act):
            label = decision_owner_label(defect, by_workshop=by_workshop)
            if label not in labels:
                labels.append(label)
    return ', '.join(labels) or 'ответственные'


def _get_act_detail_context(
    act,
    user,
    comment_form=None,
    attachment_form=None,
    ko_decision_form=None,
    ko_decision_formset=None,
    detail_tab='work',
    to_analysis_form=None,
):
    # Shared with the live fragments, so a refreshed block and a reload can
    # never disagree.
    history_events = get_history_events(act)
    history_groups = group_history_events(history_events)
    comments = get_act_comments(act)
    # The defects themselves are the only defect data there is: an act without
    # them renders the neutral empty state, never a reconstructed row.
    defect_rows = list(act.defects.select_related('defect_type', 'operation'))
    combined = workshops.uses_combined_to(act)
    decision_form_id = 'to-analysis-form' if combined else 'ko-decision-form'
    if ko_decision_formset is None and defect_rows:
        ko_decision_formset = ActDefectKoDecisionFormSet(
            queryset=_decidable_defects_queryset(act, user)
        )
    if ko_decision_formset is not None:
        for field in ko_decision_formset.management_form.fields.values():
            field.widget.attrs['form'] = decision_form_id
        ko_forms = list(ko_decision_formset)
        for form in ko_forms:
            for field in form.fields.values():
                field.widget.attrs['form'] = decision_form_id
    else:
        ko_forms = []
    if ko_decision_form is None:
        ko_decision_form = KoDecisionForm(instance=act)
    for field in ko_decision_form.fields.values():
        field.widget.attrs['form'] = 'ko-decision-form'
    defect_decision_rows = _defect_decision_rows(defect_rows, ko_forms, act=act)
    # Whose decisions the act would still wait for once this user saves theirs:
    # names the КО button «Сохранить решения КО» instead of «Передать в ТО».
    own_ids = {form.instance.pk for form in ko_forms}
    ko_waiting_for_others = ', '.join(dict.fromkeys(
        row['ko_pending_label']
        for row in defect_decision_rows
        if row['ko_pending_label'] and row['defect'].pk not in own_ids
    ))
    attachments = [
        {
            'object': attachment,
            'formatted_size': format_file_size(attachment.file_size),
            'can_delete': can_delete_attachment(attachment, user),
        }
        for attachment in act.attachments.select_related('uploaded_by')
    ]
    root_analyses = list(
        act.root_analyses.prefetch_related(
            'corrective_actions__department',
            'corrective_actions__assignees__user__userprofile',
            # `tasks` is a list now, not a single task: a corrective action
            # marked `split_for_assignees` produced one task per assignee.
            'corrective_actions__tasks__status',
            'corrective_actions__tasks__assignees__user__userprofile',
            'corrective_actions__tasks__completed_by',
        )
    )
    related_tasks = get_related_tasks(act, user)
    available_actions = get_available_act_actions(act, user)
    if not defect_rows and available_actions['ko_decision']:
        # An empty legacy act can be readable to a workshop user whose queue
        # does not contain it. Use the same gate as the decision POST.
        available_actions['ko_decision'] = get_visible_acts_for_user(user).filter(pk=act.pk).exists()
    context = {
        'active_page': 'acts',
        'header_title': '',
        'act': act,
        'combined_to': combined,
        'act_post_field_limit': settings.DATA_UPLOAD_MAX_NUMBER_FIELDS,
        'decision_label': stages.DECISION,
        'decision_comment_label': 'Комментарий к решению',
        'analysis_label': stages.ANALYSIS,
        'today': timezone.localdate(),
        'detail_tab': _get_detail_tab(detail_tab),
        'available_actions': available_actions,
        'defect_rows': defect_rows,
        'defect_decision_rows': defect_decision_rows,
        'history_events': history_events,
        'history_groups': history_groups,
        'comments': comments,
        'can_contribute': can_contribute_to_act(act, user),
        'comment_form': comment_form or ActCommentForm(),
        'to_analysis_form': to_analysis_form or ToAnalysisStructureForm(root_analyses=root_analyses),
        'root_analyses': root_analyses,
        'analysis_departments': Department.objects.filter(is_active=True),
        'analysis_users': User.objects.filter(
            is_active=True, userprofile__is_active=True
        ).select_related('userprofile').order_by('username'),
        'ko_decision_form': ko_decision_form,
        'ko_waiting_for_others': ko_waiting_for_others,
        'ko_decision_formset': ko_decision_formset,
        'attachments': attachments,
        'attachment_form': attachment_form or ActAttachmentForm(),
        'related_tasks': related_tasks,
        'route_steps': build_route_steps(act),
    }
    if context['detail_tab'] == 'attachments':
        context.update(_document_link_context(user, act=act))
    return context


def _document_link_context(user, *, act):
    """«Нормативные документы»: read from Documentation, which owns the links."""
    from documents.permissions import can_link_document_to_act
    from documents.selectors import build_document_links_for, build_linkable_documents

    can_link = can_link_document_to_act(act, user)
    return {
        'document_links': build_document_links_for(user, act=act),
        'can_link_documents': can_link,
        'linkable_documents': build_linkable_documents(user) if can_link else [],
    }
