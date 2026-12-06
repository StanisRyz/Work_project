from django import forms
from django.contrib import admin
from django.contrib.admin.actions import delete_selected as admin_delete_selected
from django.db import transaction
from django.urls import reverse
from django.utils.html import format_html

from .models import WindingEntry
from .permissions import can_manage_workup
from .services import (
    CalculatorValidationError,
    clean_production,
    delete_entries,
    delete_entry,
    save_admin_production,
)


class WindingProductionAdminForm(forms.ModelForm):
    class Meta:
        model = WindingEntry
        fields = (
            'batch_quantity', 'actual_batch_time_hours', 'one_c_expression',
            'employee_name', 'production_confirmed',
        )
        help_texts = {
            'one_c_expression': 'Введите число или выражение в секундах. Часы вычисляются при сохранении.',
        }

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        try:
            self.production_values = clean_production(
                cleaned['batch_quantity'], cleaned['actual_batch_time_hours'],
                cleaned['one_c_expression'], cleaned['employee_name'],
                confirmed=cleaned['production_confirmed'],
            )
        except CalculatorValidationError as error:
            field_names = {
                'batchQuantity': 'batch_quantity', 'actualBatchTimeHours': 'actual_batch_time_hours',
                'oneCExpression': 'one_c_expression', 'employeeName': 'employee_name',
            }
            for field, message in error.errors.items():
                self.add_error(field_names[field], message)
        return cleaned


@admin.register(WindingEntry)
class WindingEntryAdmin(admin.ModelAdmin):
    """Inspect calculation snapshots and manage their production data."""

    form = WindingProductionAdminForm
    actions = ('delete_selected',)
    change_list_template = 'admin/calculator/windingentry/change_list.html'
    list_display = (
        'name', 'd', 'outer_diameter', 'b', 'tape_thickness_mm', 'complexity_coefficient',
        'source', 'batch_quantity', 'actual_unit_time_hours', 'production_confirmed',
    )
    list_filter = ('source', 'production_confirmed', 'calibration_enabled', 'calculation_version')
    search_fields = ('name', 'case_key', 'employee_name')
    calculation_fields = (
        'calculator_link', 'name', 'd', 'outer_diameter', 'b', 'tape_thickness_mm',
        'height_mm', 'calibration_enabled', 'calibration_diameter_mm',
        'standard_coefficient', 'raw_complexity_coefficient', 'complexity_coefficient',
        'winding_time_seconds', 'additional_operations_time_seconds', 'total_time_seconds',
    )
    production_results = ('actual_unit_time_hours', 'one_c_hours')
    record_fields = (
        'source', 'calculation_version', 'case_key', 'calculation_signature',
        'created_by', 'created_at', 'updated_by', 'updated_at',
    )
    fieldsets = (
        ('Расчёт', {'fields': calculation_fields}),
        ('Производственные данные', {'fields': (*WindingProductionAdminForm.Meta.fields, *production_results)}),
        ('Сведения о записи', {'fields': record_fields}),
    )
    readonly_fields = (*calculation_fields, *production_results, *record_fields)

    @admin.display(description='Создание и пересчёт')
    def calculator_link(self, obj):
        return format_html('<a href="{}">Открыть калькулятор</a>', reverse('calculator:page'))

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and can_manage_workup(request.user)

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and can_manage_workup(request.user)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        # Django opens the Admin transaction before fetching the change object.
        if request.method == 'POST' and getattr(request.resolver_match, 'url_name', None) == (
            'calculator_windingentry_change'
        ):
            return queryset.select_for_update()
        return queryset

    def save_model(self, request, obj, form, change):
        save_admin_production(request.user, obj, form.production_values)

    def delete_model(self, request, obj):
        delete_entry(obj)

    def delete_queryset(self, request, queryset):
        delete_entries(queryset)

    @admin.action(permissions=['delete'], description=admin_delete_selected.short_description)
    @transaction.atomic
    def delete_selected(self, request, queryset):
        # Keep the built-in confirmation and audit entries in the same transaction.
        return admin_delete_selected(self, request, queryset)
