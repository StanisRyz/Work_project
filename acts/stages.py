"""Visible names for the ordinary act workflow. Stored codes and audit labels remain stable."""

CREATION = 'Создание ОТК'
DECISION = 'Решение'
ANALYSIS = 'Анализ'
REVIEW = 'Проверка ОТК'
ARCHIVE = 'Архив'
REWORK = 'Доработка ОТК'

ACT_STAGE_LABELS = {
    'CREATED_OTK': CREATION,
    'KO_REVIEW': DECISION,
    'TO_ANALYSIS': ANALYSIS,
    'OTK_REVIEW': REVIEW,
    'ARCHIVED': ARCHIVE,
}
WORKFLOW_TASK_STAGE_LABELS = {**ACT_STAGE_LABELS, 'OTK_REWORK': REWORK}


def status_label(status):
    return ACT_STAGE_LABELS.get(status.code, status.name)
