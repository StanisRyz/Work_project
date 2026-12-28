from django.contrib import admin

from ecosystem.admin import ReadOnlyAdminMixin

from .models import Task, TaskAssignee, TaskAttachment, TaskReopening


@admin.register(Task)
class TaskAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """A diagnostic view of tasks, not a second way to run the workflow.

    The source columns are here so a support question — *where did this task
    come from?* — is answerable without a shell. Everything stays read-only:
    tasks are created and completed by services, never in Admin.
    """

    list_display = (
        'id', 'source_type', 'workflow_stage', 'source_reference', 'status',
        'task_text', 'department', 'due_date', 'created_at',
    )
    search_fields = ('task_text', 'act__number', 'assignees__user__username')
    list_filter = ('source_type', 'status', 'department', 'due_date', 'created_at')
    # Act decisions are displayed only by the permission-checked task views.
    exclude = ('journal_snapshot',)
    readonly_fields = ('created_at',)

    @admin.display(description='Источник')
    def source_reference(self, obj):
        """The one relation that actually identifies this task's origin."""
        if obj.source_type in {
            Task.SourceType.ACT,
            Task.SourceType.ACT_WORKFLOW,
            Task.SourceType.ACT_REJECTION,
            Task.SourceType.ACT_PRINT,
            Task.SourceType.ACT_JOURNAL,
        }:
            return obj.act
        if obj.source_type == Task.SourceType.PROTOCOL_ACTION:
            return obj.protocol_action
        return obj.protocol


@admin.register(TaskAssignee)
class TaskAssigneeAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ('task', 'user')
    search_fields = ('task__task_text', 'user__username')


@admin.register(TaskAttachment)
class TaskAttachmentAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Diagnostics only: files are uploaded through the task page, never here."""

    list_display = ('id', 'task', 'original_name', 'file_size', 'uploaded_by', 'created_at')
    search_fields = ('original_name', 'task__task_text')
    list_filter = ('created_at',)
    readonly_fields = ('created_at',)


@admin.register(TaskReopening)
class TaskReopeningAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """Diagnostics only: a task is returned to work on its page, never here."""

    list_display = ('id', 'task', 'reopened_by', 'reopened_at')
    search_fields = ('task__task_text', 'reason')
    list_filter = ('reopened_at',)
    readonly_fields = ('reopened_at',)
