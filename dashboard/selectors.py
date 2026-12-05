"""The dashboard preview of the current user’s open tasks."""

from tasks.permissions import get_visible_tasks_queryset
from tasks.presentation import describe_task


# Keep the registry's permission and assignment scope, but materialize only
# a bounded preview. Its total also includes tasks beyond the preview.
TASK_LIMIT = 24
NO_SCRIPT_LIMIT = 8


def get_my_active_tasks(user, *, due_from=None, due_until=None):
    tasks = (
        get_visible_tasks_queryset(user)
        .filter(assignees__user=user)
        # Every task that is over, not only the completed ones: a `CANCELLED`
        # task was withdrawn and must not sit on somebody's dashboard.
        .exclude(status__is_final=True)
        .order_by('due_date', 'pk')
        .distinct()
    )
    if due_from is not None:
        tasks = tasks.filter(due_date__gte=due_from)
    if due_until is not None:
        tasks = tasks.filter(due_date__lte=due_until)
    rows = [describe_task(task) for task in tasks[:TASK_LIMIT]]
    total = tasks.count() if len(rows) == TASK_LIMIT else len(rows)
    return rows, max(total, len(rows))
