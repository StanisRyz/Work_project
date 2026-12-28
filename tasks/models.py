"""Tasks, and where a task came from.

A `Task` is the shared unit of work employees see in «Задачи». It is created
by a workflow service — never by hand — and `source_type` is the single
authoritative answer to *what produced it*. The nullable source relations
below exist so more than one origin can be represented; they are never the
thing domain logic branches on, because a nullable relation cannot tell an
absent origin from a wrong one.

Exactly one shape is valid per source type, enforced both by `clean()` (with
readable messages) and by a database check constraint (the last line of
defence). Three of those shapes — `ACT`, `PROTOCOL_ACTION` and `SMK` — come in
a shared and a split variant, told apart by `individual_assignee`: NULL for the
one task everybody shares, set for the one task split off for that person.

Two of the source types are *routing* entries rather than work:
`PROTOCOL_APPROVAL` and `ACT_WORKFLOW`. Neither is completed with an
execution comment — their real action is taken on the source document, and
the document's workflow service closes them.
"""

from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from accounts.models import Department
from acts.models import Act, ActCorrectiveAction, ActRootAnalysis
from protocols.models import Protocol, ProtocolAction
from references.models import TaskStatus
from smk.models import SmkCorrectiveAction, SmkSource


class Task(models.Model):
    class SourceType(models.TextChoices):
        ACT = 'ACT', 'По акту'
        PROTOCOL_APPROVAL = 'PROTOCOL_APPROVAL', 'Согласование протокола'
        PROTOCOL_ACTION = 'PROTOCOL_ACTION', 'По протоколу'
        # A routing entry for the stage an act is currently waiting on, not a
        # corrective action. Deliberately a separate type from `ACT`, which
        # requires the act → root analysis → corrective action chain and is
        # completed by an employee; this one is opened and closed by
        # `acts/services.py` as the act moves.
        ACT_WORKFLOW = 'ACT_WORKFLOW', 'Этап обработки акта'
        # Real, executable work for ПДО: products the КО decision prohibited
        # from use have to be re-planned. Unlike `ACT_WORKFLOW` it is completed
        # by the employee in the ordinary way, and unlike `ACT` it comes from
        # the КО decision rather than from the ТО analysis, so it has no
        # corrective-action chain to hang on.
        ACT_REJECTION = 'ACT_REJECTION', 'Брак по акту'
        # ACT_PRINT remains readable and executable on existing tasks.
        # New decisions issue only the masters’ journal entry.
        ACT_PRINT = 'ACT_PRINT', 'Печать акта для ОТК'
        ACT_JOURNAL = 'ACT_JOURNAL', 'Журнал решений КО'
        # A корректирующее мероприятие from an Отдел СМК audit record. An
        # ordinary work item — completed by its исполнитель with an execution
        # comment, exactly like `PROTOCOL_ACTION` — and its own source type so
        # the registry can name and filter it without reading a relation.
        SMK = 'SMK', 'СМК'
        SMK_DESIGN = 'SMK_DESIGN', 'Разработка КМ СМК'
        # A «Сообщить об ошибке» report from the topbar. Real, executable work
        # like `SMK` and `PROTOCOL_ACTION` — somebody has to look at the bug —
        # but it belongs to the people flagged `is_bug_responsible` rather than
        # to a department, so it is the one work item with no `department`.
        BUG = 'BUG', 'Ошибка в системе'
        # «Документация». Two routing entries — acknowledging a version and
        # approving one are both done on the document page, which closes the
        # task — and one real work item: reviewing a document whose review
        # date is near, completed like any task. All three hang on the version
        # they are about.
        DOCUMENT_ACK = 'DOCUMENT_ACK', 'Ознакомление с документом'
        DOCUMENT_APPROVAL = 'DOCUMENT_APPROVAL', 'Согласование документа'
        DOCUMENT_REVIEW = 'DOCUMENT_REVIEW', 'Пересмотр документа'
        # A card on a kanban board (`boards`). Ordinary work, completed by an
        # исполнитель with an execution comment; the card is where the board
        # keeps its column and order, the task is the work itself.
        BOARD = 'BOARD', 'Доска'

    class WorkflowStage(models.TextChoices):
        """Which act stage an `ACT_WORKFLOW` task represents.

        Persisted rather than read back off `Act.status`: a closed task must
        keep saying what it was for, and the act has long moved on by then.
        """

        KO_REVIEW = 'KO_REVIEW', 'Рассмотрение КО'
        TO_ANALYSIS = 'TO_ANALYSIS', 'Анализ ТО'
        OTK_REVIEW = 'OTK_REVIEW', 'Итоговая проверка ОТК'
        OTK_REWORK = 'OTK_REWORK', 'Доработка ОТК'

    # `default` is what let the existing production rows take a value when the
    # column was added, and it keeps a source type from ever being NULL. It is
    # not a licence to omit the field: every service states it explicitly, and
    # a protocol-shaped task left on the default is refused by the constraint
    # below rather than silently stored as an act task.
    source_type = models.CharField(
        'Тип источника',
        max_length=32,
        choices=SourceType.choices,
        default=SourceType.ACT,
    )
    # A foreign key rather than a one-to-one, for the same reason
    # `protocol_action` is one: a corrective action marked
    # `split_for_assignees` produces one independent task per assignee. How
    # many tasks it may own is stated by the two unique constraints below, not
    # by the relation.
    source_action = models.ForeignKey(
        ActCorrectiveAction,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Исходное корректирующее мероприятие',
    )
    act = models.ForeignKey(
        Act, on_delete=models.PROTECT, related_name='tasks',
        null=True, blank=True, verbose_name='Акт',
    )
    root_analysis = models.ForeignKey(
        ActRootAnalysis,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Корневая причина',
    )
    protocol = models.ForeignKey(
        Protocol,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Протокол',
    )
    # A foreign key rather than a one-to-one, because a decision marked
    # `split_for_assignees` produces one independent task per assignee. How
    # many tasks a decision may own is therefore not left to the relation: the
    # two unique constraints below say it exactly — at most one shared task,
    # and at most one task per individual assignee.
    protocol_action = models.ForeignKey(
        ProtocolAction,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Задача протокола',
    )
    smk_source = models.ForeignKey(
        SmkSource,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Запись СМК',
    )
    # One task per measure in the shared mode, one per исполнитель in the split
    # one — stated by the two unique constraints below rather than by the
    # relation, exactly as the act and protocol fan-outs are.
    smk_action = models.ForeignKey(
        SmkCorrectiveAction,
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Корректирующее мероприятие СМК',
    )
    smk_design = models.OneToOneField(
        'smk.SmkActionDesign', on_delete=models.PROTECT, related_name='task',
        null=True, blank=True, verbose_name='Поручение на разработку КМ',
    )
    # The report this task came out of. `PROTECT` like every other source
    # relation: a report a task hangs on must not be deletable out from under
    # it. One task per report — the unique constraint below, not a check here.
    bug_report = models.ForeignKey(
        'bugs.BugReport',
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Сообщение об ошибке',
    )
    # The document version a `DOCUMENT_*` task is about: the version to read,
    # to approve, or — for a review — the one in force when the review fell
    # due. `PROTECT`, so a document with task history is never purged from the
    # trash out from under it.
    document_version = models.ForeignKey(
        'documents.DocumentVersion',
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Версия документа',
    )
    # The board card a `BOARD` task is the work of. One task per card —
    # `unique_board_card_task` — and `PROTECT`, so a card with task history is
    # never deleted out from under it.
    board_card = models.ForeignKey(
        'boards.BoardCard',
        on_delete=models.PROTECT,
        related_name='tasks',
        null=True,
        blank=True,
        verbose_name='Карточка доски',
    )
    # Which single assignee this task was split off for — of `source_action`
    # for an act task, of `protocol_action` for a protocol one — and NULL for a
    # shared task. The one field that tells the two modes apart, and the same
    # field for both domains rather than one each. It is not the assignee list:
    # `TaskAssignee` still owns that, and for a split task holds exactly this
    # same user.
    individual_assignee = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='individual_protocol_tasks',
        null=True,
        blank=True,
        verbose_name='Персональный исполнитель',
    )
    # Filled for `ACT_WORKFLOW` only, and blank for every other source. It is
    # the historical meaning of the row: which stage of the act's route this
    # queue entry stood for when it was opened.
    workflow_stage = models.CharField(
        'Этап маршрута акта',
        max_length=32,
        choices=WorkflowStage.choices,
        blank=True,
    )
    task_text = models.TextField('Задача')
    # Never fold these act details into the public task title (search, Excel,
    # dashboard). A new verdict must not rewrite a completed journal entry.
    journal_snapshot = models.JSONField('Решения для журнала', null=True, blank=True, editable=False)
    # Required for every real work item and enforced as such by the source
    # constraint below. Nullable because an `ACT_WORKFLOW` entry belongs to a
    # *role* — every active КО, ТО or ОТК employee — and a `BUG` one to the
    # accounts flagged «Ответственный за ошибки»; neither has a single
    # department to name.
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True,
        verbose_name='Подразделение',
    )
    due_date = models.DateField('Срок')
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name='created_tasks', verbose_name='Создал')
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    # Bumped by any save of the task row itself, which is what lets the
    # real-time sync service build a cheap revision token for tasks.
    updated_at = models.DateTimeField('Обновлена', auto_now=True)
    status = models.ForeignKey(TaskStatus, on_delete=models.PROTECT, verbose_name='Статус')
    completed_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name='completed_tasks', verbose_name='Завершил',
    )
    completed_at = models.DateTimeField('Завершена', null=True, blank=True)
    execution_comment = models.TextField('Результат выполнения', blank=True)
    # Why this task was closed without being done, and by whom. Filled only by
    # `tasks.services.cancel_task()`, which is reached only when the source
    # document a task came out of was corrected and the work was reissued as a
    # new task. Deliberately separate from `completed_by`/`completed_at`: a
    # cancelled task was never performed, and presenting it as one that was
    # would be a false record. The reason is written by the calling workflow —
    # it is the sentence a person reads on the task page, not a code.
    cancelled_at = models.DateTimeField('Отменена', null=True, blank=True)
    cancelled_by = models.ForeignKey(
        User, on_delete=models.PROTECT, null=True, blank=True,
        related_name='cancelled_tasks', verbose_name='Отменил',
    )
    cancellation_reason = models.TextField('Причина отмены', blank=True)
    # A snapshot, taken from `ProtocolAction.requires_attachment` or
    # `ActCorrectiveAction.requires_attachment` when the task is created, of
    # whether finishing this work needs at least one `TaskAttachment`.
    # Deliberately copied rather than read through the relation: the source row
    # stays editable until its task exists, and a completed task must keep
    # saying what was required of it. `complete_task()` is the authority.
    # Routing entries (`PROTOCOL_APPROVAL`, `ACT_WORKFLOW`) and `ACT_REJECTION`
    # are never given the flag; `default=False` is what every row stored before
    # this field existed carries.
    requires_attachment = models.BooleanField('Требуется вложение', default=False)

    class Meta:
        ordering = ['due_date', 'created_at']
        verbose_name = 'Задача'
        verbose_name_plural = 'Задачи'
        constraints = [
            # One constraint listing every valid shape, rather than one
            # per type: written this way an unknown `source_type` matches no
            # branch and is rejected too, so the table can never hold a mixed
            # or half-filled source.
            models.CheckConstraint(
                condition=(
                    # `individual_assignee` is left free here and in the
                    # `PROTOCOL_ACTION` branch below: NULL is a shared task,
                    # set is one split off for that person, and both are valid
                    # shapes of the same source. Only a routing entry, which
                    # nobody splits, still forbids it outright.
                    #
                    # `department__isnull=False` and `workflow_stage=''` are
                    # stated on every branch that has them, so making the
                    # column nullable for `ACT_WORKFLOW` and `BUG` relaxes
                    # nothing for the source types that already require one.
                    Q(
                        source_type='ACT',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        act__isnull=False,
                        root_analysis__isnull=False,
                        source_action__isnull=False,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        department__isnull=False,
                        workflow_stage='',
                    )
                    | Q(
                        source_type='PROTOCOL_APPROVAL',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=False,
                        protocol_action__isnull=True,
                        individual_assignee__isnull=True,
                        department__isnull=False,
                        workflow_stage='',
                    )
                    | Q(
                        source_type='PROTOCOL_ACTION',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=False,
                        protocol_action__isnull=False,
                        department__isnull=False,
                        workflow_stage='',
                    )
                    # Real ПДО work created by a КО «запретить использование»:
                    # the act and a department, but no corrective-action
                    # chain — it is not a ТО mitigation — no protocol, no
                    # stage, and nobody to split it between.
                    | Q(
                        source_type='ACT_REJECTION',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        act__isnull=False,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        individual_assignee__isnull=True,
                        department__isnull=False,
                        workflow_stage='',
                    )
                    # Printing and logging a decision are shared tasks on the
                    # act alone. Their assignees may span departments.
                    | Q(
                        source_type__in=('ACT_PRINT', 'ACT_JOURNAL'),
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        act__isnull=False,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        individual_assignee__isnull=True,
                        workflow_stage='',
                    )
                    # The routing entry for an act stage: the act alone, no
                    # corrective-action chain, no protocol, nobody to split it
                    # between — and a stage that must actually be named.
                    | (
                        Q(
                            source_type='ACT_WORKFLOW',
                            document_version__isnull=True,
                            board_card__isnull=True,
                        bug_report__isnull=True,
                            smk_source__isnull=True,
                            smk_action__isnull=True,
                            act__isnull=False,
                            root_analysis__isnull=True,
                            source_action__isnull=True,
                            protocol__isnull=True,
                            protocol_action__isnull=True,
                            individual_assignee__isnull=True,
                        )
                        # `workflow_stage` is a `CharField`, so "must be
                        # filled" is stated as "is not the empty string".
                        & ~Q(workflow_stage='')
                    )
                    # An СМК корректирующее мероприятие: the audit record and
                    # the measure together, no act and no protocol, and a
                    # department like every real work item.
                    # `individual_assignee` is left free here, as it is for the
                    # act and protocol shapes: an СМК measure produces either
                    # one shared task or one task per исполнитель, and which of
                    # the two is exactly what that column says.
                    | Q(
                        source_type='SMK',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        smk_source__isnull=False,
                        smk_action__isnull=False,
                        department__isnull=False,
                        workflow_stage='',
                    )
                    | Q(
                        source_type='SMK_DESIGN',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        bug_report__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        smk_source__isnull=False,
                        smk_action__isnull=True,
                        department__isnull=False,
                        individual_assignee__isnull=False,
                        requires_attachment=False,
                        workflow_stage='',
                    )
                    # A bug report: the report alone. No quality document of
                    # any kind, nobody to split it between — one shared task
                    # closed by whoever fixes the bug — and, uniquely among
                    # real work items, no `department`: its assignees are the
                    # accounts flagged «Ответственный за ошибки», who may sit
                    # in any number of departments, so naming one would be
                    # inventing a fact.
                    | Q(
                        source_type='BUG',
                        document_version__isnull=True,
                        board_card__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        bug_report__isnull=False,
                        individual_assignee__isnull=True,
                        department__isnull=True,
                        workflow_stage='',
                    )
                    # «Документация»: the version and the one person it is for.
                    # Acknowledging and approving are personal — one task per
                    # person, never shared, never split — and the review goes
                    # to the document's responsible. No quality record of any
                    # other kind; `department` is the owning подразделение
                    # when the document names one, so it is left free.
                    | Q(
                        source_type__in=['DOCUMENT_ACK', 'DOCUMENT_APPROVAL', 'DOCUMENT_REVIEW'],
                        document_version__isnull=False,
                        board_card__isnull=True,
                        individual_assignee__isnull=False,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        bug_report__isnull=True,
                        workflow_stage='',
                    )
                    # A board card: the card alone, the department free (a
                    # board is shared work of people from any department — new
                    # cards name none, older tasks keep theirs), nothing from
                    # any quality document, and one shared task — a card is
                    # one piece of work, never split.
                    | Q(
                        source_type='BOARD',
                        board_card__isnull=False,
                        document_version__isnull=True,
                        act__isnull=True,
                        root_analysis__isnull=True,
                        source_action__isnull=True,
                        protocol__isnull=True,
                        protocol_action__isnull=True,
                        smk_source__isnull=True,
                        smk_action__isnull=True,
                        bug_report__isnull=True,
                        individual_assignee__isnull=True,
                        workflow_stage='',
                    )
                ),
                name='task_source_relations_match_source_type',
            ),
            models.CheckConstraint(
                condition=(
                    Q(source_type='SMK_DESIGN', smk_design__isnull=False)
                    | (~Q(source_type='SMK_DESIGN') & Q(smk_design__isnull=True))
                ),
                name='task_smk_design_matches_type',
            ),
            # What the dropped one-to-one used to guarantee, now stated for the
            # shared mode alone: a decision has at most one task everybody
            # shares. Rows with a NULL `protocol_action` are all distinct to a
            # unique index, so no act task is affected.
            models.UniqueConstraint(
                fields=['protocol_action'],
                condition=Q(individual_assignee__isnull=True),
                name='unique_shared_protocol_action_task',
            ),
            # And the split mode: one task per person, so a repeated or
            # concurrent finalization cannot hand the same assignee a second
            # copy. NULLs are distinct here too, which is why the shared rule
            # above needs its own constraint.
            models.UniqueConstraint(
                fields=['protocol_action', 'individual_assignee'],
                name='unique_individual_protocol_action_task',
            ),
            # The same pair for act tasks, replacing what `source_action`'s
            # dropped one-to-one used to guarantee: at most one task everybody
            # shares, and at most one per assignee within the split. NULL
            # `source_action` rows are all distinct to a unique index, so no
            # protocol task is affected by either.
            models.UniqueConstraint(
                fields=['source_action'],
                condition=Q(individual_assignee__isnull=True),
                name='unique_shared_act_action_task',
            ),
            models.UniqueConstraint(
                fields=['source_action', 'individual_assignee'],
                name='unique_individual_act_action_task',
            ),
            # The same pair the act and protocol fan-outs already keep: at
            # most one task everybody shares, and at most one per исполнитель
            # within the split, so a retried or concurrent submission of the
            # same record cannot hand anybody a second copy. Rows of every
            # other source type have a NULL `smk_action`, and NULLs are
            # distinct to a unique index, so none is affected.
            models.UniqueConstraint(
                fields=['smk_action'],
                condition=Q(individual_assignee__isnull=True),
                name='unique_shared_smk_action_task',
            ),
            models.UniqueConstraint(
                fields=['smk_action', 'individual_assignee'],
                name='unique_individual_smk_action_task',
            ),
            # One task per bug report, so a retried submission cannot hand the
            # responsible people the same work twice. Rows of every other
            # source type have a NULL `bug_report`, and NULLs are distinct to a
            # unique index, so none is affected.
            models.UniqueConstraint(
                fields=['bug_report'],
                name='unique_bug_report_task',
            ),
            # One rejection task per act, stated by the database rather than by
            # a service check: a retried or concurrent КО transition must not
            # be able to hand ПДО the same notice twice, whatever the service
            # looked up a moment earlier. Rows of every other source type have
            # a `source_type` that fails the condition, so none is affected.
            models.UniqueConstraint(
                fields=['act'],
                condition=Q(source_type='ACT_REJECTION'),
                name='unique_act_rejection_task',
            ),
            # A person is asked to read or to approve a version once; a
            # repeated request or upload cannot hand them a second copy.
            models.UniqueConstraint(
                fields=['document_version', 'individual_assignee'],
                condition=Q(source_type='DOCUMENT_ACK'),
                name='unique_document_ack_task',
            ),
            models.UniqueConstraint(
                fields=['document_version', 'individual_assignee'],
                condition=Q(source_type='DOCUMENT_APPROVAL'),
                name='unique_document_approval_task',
            ),
            # One review task per review date of a version: the reminder
            # command may run every day and still raises it once.
            models.UniqueConstraint(
                fields=['document_version', 'due_date'],
                condition=Q(source_type='DOCUMENT_REVIEW'),
                name='unique_document_review_task',
            ),
            # One task per board card, so a retried or concurrent creation
            # cannot put the same work on the board twice.
            models.UniqueConstraint(
                fields=['board_card'],
                condition=Q(source_type='BOARD'),
                name='unique_board_card_task',
            ),
        ]

    def __str__(self):
        return f'Задача #{self.pk}: {self.task_text[:60]}'

    @property
    def is_act_task(self):
        return self.source_type == self.SourceType.ACT

    @property
    def is_protocol_approval_task(self):
        return self.source_type == self.SourceType.PROTOCOL_APPROVAL

    @property
    def is_act_workflow_task(self):
        return self.source_type == self.SourceType.ACT_WORKFLOW

    @property
    def is_act_rejection_task(self):
        return self.source_type == self.SourceType.ACT_REJECTION

    @property
    def is_act_print_task(self):
        return self.source_type == self.SourceType.ACT_PRINT

    @property
    def is_act_journal_task(self):
        return self.source_type == self.SourceType.ACT_JOURNAL

    @property
    def is_smk_task(self):
        return self.source_type == self.SourceType.SMK

    @property
    def is_bug_task(self):
        return self.source_type == self.SourceType.BUG

    @property
    def is_document_task(self):
        return self.source_type in {
            self.SourceType.DOCUMENT_ACK,
            self.SourceType.DOCUMENT_APPROVAL,
            self.SourceType.DOCUMENT_REVIEW,
        }

    @property
    def is_board_task(self):
        return self.source_type == self.SourceType.BOARD

    @property
    def is_cancelled(self):
        """Read off the stored status, never off `cancelled_at`.

        `TaskStatus` is the authority on what a task *is*; the timestamp only
        says when it got there. Asking the status keeps the page, the registry
        and the completion guard on one answer.
        """
        return self.status_id is not None and self.status.code == 'CANCELLED'

    @property
    def is_routing_task(self):
        """A queue entry whose real action happens on the source document.

        The one answer the completion guard, the task page and the attachment
        card all ask: a routing task has no execution form, is never completed
        with a comment and carries no attachments.
        """
        return self.source_type in ROUTING_SOURCE_TYPES

    def clean(self):
        """Readable source validation, including the rules SQL cannot express.

        The shape rules deliberately restate the check constraint: a service or
        a form gets a field error instead of an `IntegrityError`. Every rule
        that spans two tables lives *only* here, because no single-row check
        constraint can state one: that the source relations of an act task
        agree with each other, that a protocol task's decision belongs to its
        protocol, and that a split task's individual assignee really is an
        assignee of the source it was split off from.

        `individual_assignee` is optional for all three split-capable sources —
        `ACT`, `PROTOCOL_ACTION` and `SMK` — and forbidden on an approval task,
        which is one person's queue entry and has nothing to split.
        """
        super().clean()
        required, forbidden = {
            self.SourceType.ACT: (
                ('act', 'root_analysis', 'source_action'),
                ('protocol', 'protocol_action'),
            ),
            self.SourceType.PROTOCOL_APPROVAL: (
                ('protocol',),
                ('act', 'root_analysis', 'source_action', 'protocol_action',
                 'individual_assignee'),
            ),
            self.SourceType.PROTOCOL_ACTION: (
                ('protocol', 'protocol_action'),
                ('act', 'root_analysis', 'source_action'),
            ),
            self.SourceType.ACT_WORKFLOW: (
                ('act',),
                ('root_analysis', 'source_action', 'protocol', 'protocol_action',
                 'individual_assignee'),
            ),
            self.SourceType.ACT_REJECTION: (
                ('act',),
                ('root_analysis', 'source_action', 'protocol', 'protocol_action',
                 'individual_assignee'),
            ),
            self.SourceType.ACT_PRINT: (
                ('act',),
                ('root_analysis', 'source_action', 'protocol', 'protocol_action',
                 'individual_assignee'),
            ),
            self.SourceType.ACT_JOURNAL: (
                ('act',),
                ('root_analysis', 'source_action', 'protocol', 'protocol_action',
                 'individual_assignee'),
            ),
            self.SourceType.SMK: (
                ('smk_source', 'smk_action'),
                ('act', 'root_analysis', 'source_action', 'protocol',
                 'protocol_action'),
            ),
            self.SourceType.SMK_DESIGN: (
                ('smk_source', 'smk_design', 'individual_assignee'),
                ('act', 'root_analysis', 'source_action', 'protocol',
                 'protocol_action', 'smk_action'),
            ),
            self.SourceType.BUG: (
                ('bug_report',),
                ('act', 'root_analysis', 'source_action', 'protocol',
                 'protocol_action', 'individual_assignee', 'department'),
            ),
            **{
                source: (
                    ('document_version', 'individual_assignee'),
                    ('act', 'root_analysis', 'source_action', 'protocol', 'protocol_action'),
                )
                for source in (
                    self.SourceType.DOCUMENT_ACK,
                    self.SourceType.DOCUMENT_APPROVAL,
                    self.SourceType.DOCUMENT_REVIEW,
                )
            },
            self.SourceType.BOARD: (
                ('board_card',),
                ('act', 'root_analysis', 'source_action', 'protocol',
                 'protocol_action', 'individual_assignee'),
            ),
        }.get(self.source_type, ((), ()))
        if not required:
            raise ValidationError({'source_type': 'Неизвестный тип источника задачи.'})
        errors = {}
        source_name = self.get_source_type_display()
        if self.source_type not in (self.SourceType.SMK, self.SourceType.SMK_DESIGN):
            forbidden = (*forbidden, 'smk_source', 'smk_action')
        if self.source_type != self.SourceType.SMK_DESIGN:
            forbidden = (*forbidden, 'smk_design')
        elif self.requires_attachment:
            errors['requires_attachment'] = 'Для разработки КМ требуется описание мероприятия.'
        if (
            self.smk_design_id is not None
            and self.smk_source_id is not None
            and self.smk_design.finding.source_id != self.smk_source_id
        ):
            errors['smk_design'] = 'Поручение должно относиться к той же записи СМК.'
        # The same rule for the report relation, added once here rather than
        # restated in six `forbidden` tuples.
        if self.source_type != self.SourceType.BUG:
            forbidden = (*forbidden, 'bug_report')
        if not self.is_document_task:
            forbidden = (*forbidden, 'document_version')
        # And the board card, forbidden everywhere but on a board task.
        if self.source_type != self.SourceType.BOARD:
            forbidden = (*forbidden, 'board_card')
        for name in required:
            if getattr(self, f'{name}_id') is None:
                errors[name] = f'Обязательно для источника «{source_name}».'
        for name in forbidden:
            if getattr(self, f'{name}_id') is not None:
                errors[name] = f'Недопустимо для источника «{source_name}».'
        if (
            self.smk_action_id is not None
            and self.smk_source_id is not None
            and self.smk_action.source_id != self.smk_source_id
        ):
            errors['smk_action'] = (
                'Корректирующее мероприятие должно относиться к той же записи СМК.'
            )
        if (
            self.protocol_action_id is not None
            and self.protocol_id is not None
            and self.protocol_action.protocol_id != self.protocol_id
        ):
            errors['protocol_action'] = 'Задача протокола должна принадлежать тому же протоколу.'
        # The act source relations must describe one chain, not three
        # independent rows: the corrective action's root analysis is the task's
        # root analysis, and that analysis belongs to the task's act.
        if self.source_action_id is not None and self.root_analysis_id is not None:
            if self.source_action.root_analysis_id != self.root_analysis_id:
                errors['source_action'] = (
                    'Корректирующее мероприятие должно относиться к указанной корневой проработке.'
                )
        if self.root_analysis_id is not None and self.act_id is not None:
            if self.root_analysis.act_id != self.act_id:
                errors['root_analysis'] = (
                    'Корневая проработка должна относиться к тому же акту.'
                )
        if self.individual_assignee_id is not None:
            if self.protocol_action_id is not None and not self.protocol_action.assignees.filter(
                user_id=self.individual_assignee_id
            ).exists():
                errors['individual_assignee'] = (
                    'Персональная задача создаётся только на исполнителя этой задачи протокола.'
                )
            if self.source_action_id is not None and not self.source_action.assignees.filter(
                user_id=self.individual_assignee_id
            ).exists():
                errors['individual_assignee'] = (
                    'Персональная задача создаётся только на исполнителя этого '
                    'корректирующего мероприятия.'
                )
            if self.smk_action_id is not None and not self.smk_action.assignees.filter(
                user_id=self.individual_assignee_id
            ).exists():
                errors['individual_assignee'] = (
                    'Персональная задача создаётся только на исполнителя этого '
                    'мероприятия СМК.'
                )
        # The stage is what an `ACT_WORKFLOW` row *means*, and it is
        # meaningless anywhere else; `department` is required by every real
        # work item and unavailable for a role-wide routing entry.
        if self.source_type == self.SourceType.ACT_WORKFLOW:
            if not self.workflow_stage:
                errors['workflow_stage'] = f'Обязательно для источника «{source_name}».'
        else:
            if self.workflow_stage:
                errors['workflow_stage'] = f'Недопустимо для источника «{source_name}».'
            # Every real work item names a department — except a bug report,
            # whose assignees are chosen by an individual flag and may sit in
            # any number of departments (`BUG` already forbids it above, so it
            # is only excluded from the *required* half here), a document task,
            # and a board card, the shared work of a board's members from any
            # number of departments, where it is free.
            if (
                required
                and self.source_type not in (
                    self.SourceType.BUG, self.SourceType.BOARD,
                    self.SourceType.ACT_PRINT, self.SourceType.ACT_JOURNAL,
                )
                and not self.is_document_task
                and self.department_id is None
            ):
                errors['department'] = f'Обязательно для источника «{source_name}».'
        if errors:
            raise ValidationError(errors)


# The queue entries whose real action happens on the source document —
# `Task.is_routing_task`, and the same set written as a filter by
# `tasks.permissions.completable_task_ids()`.
ROUTING_SOURCE_TYPES = frozenset({
    Task.SourceType.PROTOCOL_APPROVAL,
    Task.SourceType.ACT_WORKFLOW,
    # Read or approved on the document page, which closes the task.
    Task.SourceType.DOCUMENT_ACK,
    Task.SourceType.DOCUMENT_APPROVAL,
})


class TaskAssignee(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name='assignees', verbose_name='Задача')
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name='task_assignments', verbose_name='Исполнитель')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['task', 'user'], name='unique_task_assignee')]
        verbose_name = 'Исполнитель задачи'
        verbose_name_plural = 'Исполнители задач'

    def __str__(self):
        return f'{self.task}: {self.user}'


def task_attachment_upload_to(instance, filename):
    """`tasks/attachments/<task_id>/<uuid>.<ext>` — never the browser's name.

    The same shape act and protocol attachments use: a UUID file name means an
    uploaded name can neither collide, escape its directory, nor become a
    guessable URL. `MEDIA_ROOT` is not published by the web server, so the file
    is only ever reachable through the permission-checked download view.
    """
    extension = Path(filename).suffix.lower()
    task_id = instance.task_id or 'unassigned'
    return f'tasks/attachments/{task_id}/{uuid4().hex}{extension}'


class TaskAttachment(models.Model):
    """A file attached to an ordinary, executable task.

    Optional by default: a task is completed with its execution comment and
    zero attachments, exactly as before. The one exception is a task created
    with `Task.requires_attachment`, which `complete_task()` refuses to close
    until at least one of these rows exists — the requirement is that task's
    own snapshot and is enforced there alone. Uploading stays a separate
    request from completing either way.

    Routing tasks (`PROTOCOL_APPROVAL`, `ACT_WORKFLOW`) carry no attachments —
    their real action happens on the source document, which has attachments of
    its own. `tasks.permissions` states that rule; the model only stores.
    """

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='attachments',
        verbose_name='Задача',
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='task_attachments',
        verbose_name='Загрузил',
        blank=True,
        null=True,
    )
    file = models.FileField('Файл', upload_to=task_attachment_upload_to)
    original_name = models.CharField('Исходное имя файла', max_length=255)
    file_size = models.PositiveIntegerField('Размер файла', default=0)
    content_type = models.CharField('Тип содержимого', max_length=120, blank=True)
    created_at = models.DateTimeField('Загружено', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Вложение задачи'
        verbose_name_plural = 'Вложения задач'

    def __str__(self):
        return f'Задача #{self.task_id}: {self.original_name}'


class TaskReopening(models.Model):
    """One «Вернуть в работу» of a completed task, with the reason it was given.

    Append-only and written by `tasks.services.reopen_task()` alone, inside the
    reopening's transaction under the task's row lock, so a refused or
    rolled-back return leaves no row. The reason is required there — a task
    taken back out of «Архив» must say why — and is what the исполнитель reads
    on the task page («История возвратов»).

    Reopening clears `Task.completed_by`/`completed_at`, so the completion it
    withdrew is snapshotted here: who closed the task, when, and the result
    they wrote. The history therefore keeps every completion that was
    returned, not only the last one.
    """

    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='reopenings',
        verbose_name='Задача',
    )
    reason = models.TextField('Причина возврата')
    reopened_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='task_reopenings',
        verbose_name='Вернул в работу',
    )
    reopened_at = models.DateTimeField('Возвращена в работу', auto_now_add=True)
    previous_completed_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='+',
        null=True,
        blank=True,
        verbose_name='Завершил до возврата',
    )
    previous_completed_at = models.DateTimeField('Завершена до возврата', null=True, blank=True)
    previous_execution_comment = models.TextField('Результат до возврата', blank=True)

    class Meta:
        ordering = ['-reopened_at', '-pk']
        verbose_name = 'Возврат задачи в работу'
        verbose_name_plural = 'Возвраты задач в работу'
        constraints = [
            # The reason is the point of the record: never empty, whatever path
            # wrote the row.
            models.CheckConstraint(
                condition=~Q(reason=''),
                name='task_reopening_reason_not_empty',
            ),
        ]

    def __str__(self):
        return f'Задача #{self.task_id}: возврат {self.reopened_at:%d.%m.%Y %H:%M}'
