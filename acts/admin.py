from collections import defaultdict

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import redirect
from django.template.response import TemplateResponse

from ecosystem.admin import ReadOnlyAdminMixin

from . import routing, stages
from .models import (
    Act, ActAttachment, ActComment, ActDefect, ActHistoryEvent,
    ActWorkflowResponsibility, ActWorkflowRouting,
)
from .routing_admin import can_configure_act_routing, eligible_profiles, save_act_routing


class ActDefectInline(ReadOnlyAdminMixin, admin.TabularInline):
    model = ActDefect
    extra = 0
    fields = ('workshop', 'znp_number', 'party_number', 'defect_type', 'operation', 'mp_type', 'checked_quantity', 'nonconforming_quantity', 'description', 'detected_at')


@admin.register(Act)
class ActAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (ActDefectInline,)
    list_display = (
        'number',
        'status',
        'customer',
        'order_number',
        'nomenclature',
        'priority',
        'created_by',
        'due_date',
        'created_at',
    )
    # ЗНП and the party number belong to the defects, so the search reaches them
    # through the relation instead of a summary column on the act.
    search_fields = (
        'number',
        'customer',
        'order_number',
        'nomenclature',
        'defects__znp_number',
        'defects__party_number',
    )
    list_filter = ('status', 'priority', 'created_at')
    readonly_fields = ('created_at', 'updated_at', 'ko_decision_at', 'to_analysis_at', 'closed_at')
    fieldsets = (
        (
            None,
            {
                'fields': (
                    'number',
                    'created_by',
                    'customer',
                    'order_number',
                    'nomenclature',
                    'kd_designation',
                    'priority',
                    'status',
                    'due_date',
                )
            },
        ),
        (
            'Решение КО',
            {
                'fields': (
                    'ko_decision',
                    'ko_comment',
                    'ko_decision_by',
                    'ko_decision_at',
                )
            },
        ),
        (
            'Анализ ТО',
            {
                'fields': (
                    'to_root_cause',
                    'to_action_summary',
                    'to_analysis_by',
                    'to_analysis_at',
                )
            },
        ),
        (
            'Закрытие',
            {
                'fields': (
                    'closed_by',
                    'closed_at',
                    'closing_comment',
                )
            },
        ),
        (
            'Служебные поля',
            {
                'fields': (
                    'created_at',
                    'updated_at',
                )
            },
        ),
    )


@admin.register(ActDefect)
class ActDefectAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('act', 'workshop', 'znp_number', 'party_number', 'defect_type', 'operation', 'mp_type', 'checked_quantity', 'nonconforming_quantity', 'detected_at', 'created_at')
    search_fields = ('act__number', 'description', 'defect_type__name')
    list_filter = ('workshop', 'defect_type', 'detected_at', 'created_at')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(ActHistoryEvent)
class ActHistoryEventAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('act', 'event_type', 'user', 'from_status', 'to_status', 'created_at')
    search_fields = ('act__number', 'message', 'user__username')
    list_filter = ('event_type', 'created_at')
    readonly_fields = ('created_at',)


@admin.register(ActComment)
class ActCommentAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('act', 'author', 'short_text', 'created_at', 'updated_at')
    search_fields = ('act__number', 'text', 'author__username')
    list_filter = ('created_at', 'updated_at')
    readonly_fields = ('created_at', 'updated_at')

    def short_text(self, obj):
        return obj.text[:80]

    short_text.short_description = 'Комментарий'


@admin.register(ActAttachment)
class ActAttachmentAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        'act',
        'original_name',
        'uploaded_by',
        'file_size',
        'content_type',
        'uploaded_at',
    )
    search_fields = ('act__number', 'original_name', 'description', 'uploaded_by__username')
    list_filter = ('uploaded_at', 'content_type')
    readonly_fields = ('file_size', 'content_type', 'uploaded_at')


class RoutingEmployeeField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, profile):
        username = profile.user.get_username()
        name = profile.display_name
        return f'{name} ({username})' if name != username else username


class ActRoutingAdminForm(forms.Form):
    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    enabled = forms.BooleanField(label='Включить именные назначения', required=False)

    def __init__(self, settings, *args, **kwargs):
        super().__init__(*args, label_suffix='', **kwargs)
        self.initial.update(revision=settings.revision, enabled=settings.enabled)
        self.fields['enabled'].disabled = settings.enabled
        assignments = defaultdict(list)
        for scope, pk in ActWorkflowResponsibility.objects.values_list('scope', 'profile_id'):
            assignments[scope].append(pk)
        for scope in routing.Scope:
            self.fields[scope] = RoutingEmployeeField(
                label=scope.label, queryset=eligible_profiles(scope), required=False,
                widget=forms.CheckboxSelectMultiple,
            )
            self.initial[scope] = assignments[scope]

    def save(self, actor):
        return save_act_routing(
            actor=actor, enabled=self.cleaned_data['enabled'], revision=self.cleaned_data['revision'],
            selected={scope: {profile.pk for profile in self.cleaned_data[scope]} for scope in routing.Scope},
        )


@admin.register(ActWorkflowRouting)
class ActWorkflowRoutingAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return can_configure_act_routing(request.user)

    def has_view_permission(self, request, obj=None):
        return can_configure_act_routing(request.user)

    def has_change_permission(self, request, obj=None):
        return can_configure_act_routing(request.user)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_permission(request):
            raise PermissionDenied
        return redirect('admin:acts_actworkflowrouting_change', object_id=1)

    def change_view(self, request, object_id, form_url='', extra_context=None):
        if not self.has_change_permission(request) or object_id != '1':
            raise PermissionDenied
        settings = routing.routing_settings() or ActWorkflowRouting(pk=1)
        form = ActRoutingAdminForm(settings, request.POST if request.method == 'POST' else None)
        if request.method == 'POST' and form.is_valid():
            try:
                with transaction.atomic():
                    saved, audit = form.save(request.user)
                    if audit:
                        self.log_change(request, saved, audit)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                self.message_user(request, 'Назначения ответственных сохранены.', messages.SUCCESS)
                return redirect('admin:acts_actworkflowrouting_change', object_id=1)
        context = {
            **self.admin_site.each_context(request),
            'opts': self.model._meta,
            'title': 'Ответственные за проработку актов',
            'form': form,
            'enabled': settings.enabled,
            'groups': [
                (heading, [form[scope] for scope in routing.Scope if scope.startswith(prefix)])
                for prefix, heading in (
                    ('KO_', stages.DECISION), ('TO_', stages.ANALYSIS),
                    ('OTK_', 'Работа ОТК'), ('JOURNAL_', 'Запись в журнал'),
                )
            ],
        }
        return TemplateResponse(
            request, 'admin/acts/routing.html', context,
            status=400 if request.method == 'POST' else 200,
        )
