import re
from pathlib import Path
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from ecosystem.workdays import add_working_days
from references.models import ActStatus, DefectType, Operation, Priority
from accounts.models import Department

from . import stages
from .workshops import LAB_SHOP, PIR_SHOP, RL_SHOP, TR_SHOP


ACT_STATUS_CODES = {
    'CREATED_OTK': 'CREATED_OTK',
    'KO_REVIEW': 'KO_REVIEW',
    'TO_ANALYSIS': 'TO_ANALYSIS',
    'OTK_REVIEW': 'OTK_REVIEW',
    'ARCHIVED': 'ARCHIVED',
    'ACTIONS_ASSIGNED': 'ACTIONS_ASSIGNED',
    'CLOSED': 'CLOSED',
    'CANCELLED': 'CANCELLED',
}


def get_act_status(code):
    try:
        return ActStatus.objects.get(code=ACT_STATUS_CODES[code])
    except KeyError as exc:
        raise ValidationError(f'Unknown act status code: {code}') from exc
    except ActStatus.DoesNotExist as exc:
        raise ValidationError(
            f'Required act status "{ACT_STATUS_CODES[code]}" is missing. Run seed_references first.'
        ) from exc


# How long ОТК, КО and ТО together have to process a new act. Working days
# only — `ecosystem.workdays` is the one place weekday arithmetic lives.
ACT_REVIEW_WORKING_DAYS = 3


def calculate_act_due_date(created_on=None):
    """The act's review deadline: its creation date plus three working days.

    Counted Monday–Friday with no holiday calendar and without counting the
    creation day itself, so Monday → Thursday, Thursday → Tuesday and Friday →
    Wednesday. `created_on` defaults to today because `Act.created_at` is
    `auto_now_add` and therefore unknown until the row is written — the caller
    computes the deadline from the same local date the row will record.

    Deliberately *not* derived from a defect's `detected_at`: editing defect
    data later must never move the act's deadline.
    """
    return add_working_days(created_on or timezone.localdate(), ACT_REVIEW_WORKING_DAYS)


def act_attachment_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    act_id = instance.act_id or 'unassigned'
    return f'acts/attachments/{act_id}/{uuid4().hex}{extension}'


ACT_NUMBER_PREFIX = 'АОК'
ACT_NUMBER_SUFFIX_LENGTH = 5
# Matches the canonical АОК-YYYY-SUFFIX form the server builds. The suffix is
# whatever the user typed, left-padded with zeros, so it is not restricted to
# digits. Historical numbers in any other shape simply do not match.
ACT_NUMBER_PATTERN = re.compile(
    rf'^{ACT_NUMBER_PREFIX}-(\d{{4}})-(.{{{ACT_NUMBER_SUFFIX_LENGTH}}})$'
)


def format_act_number(suffix, year=None):
    """Build the public act number from a user-entered suffix.

    The year always comes from the server clock and the suffix is left-padded
    with zeros to exactly `ACT_NUMBER_SUFFIX_LENGTH` characters, so the browser
    can never decide either half of the final number.
    """
    text = (suffix or '').strip()
    year = year if year is not None else timezone.localdate().year
    return f'{ACT_NUMBER_PREFIX}-{year}-{text.rjust(ACT_NUMBER_SUFFIX_LENGTH, "0")}'


def act_number_suffix(number):
    """Return the suffix of a canonical act number, or `None` for legacy ones."""
    match = ACT_NUMBER_PATTERN.match((number or '').strip())
    return match.group(2) if match else None


class Act(models.Model):
    """Document- and workflow-level data of an act.

    The act owns its public number, creator, customer, order, nomenclature, КД
    designation, type, status/priority, the КО/ТО/approval/closing workflow and
    the timestamps. Defect data — workshop, ЗНП, party, defect type, operation,
    МП type, description, detected date, quantities and the per-defect КО
    decision — lives in `ActDefect` and nowhere else. The act carries no summary
    of its first defect: read `act.defects` instead.
    """

    class Type(models.TextChoices):
        OPERATIONAL_CONTROL = 'OPERATIONAL_CONTROL', 'Операционный контроль'
        INCOMING_CONTROL = 'INCOMING_CONTROL', 'Входной контроль'

    class KoDecision(models.TextChoices):
        PROHIBIT_USE = 'PROHIBIT_USE', 'Запретить использование'
        ALLOW_NO_REWORK = (
            'ALLOW_NO_REWORK',
            'Разрешить использование изделия с отклонением без доработки',
        )
        ALLOW_WITH_REWORK = (
            'ALLOW_WITH_REWORK',
            'Разрешить использование изделия с отклонением с доработкой',
        )
        ALLOW_NO_DEVIATION_REWORK = (
            'ALLOW_NO_DEVIATION_REWORK',
            'Разрешить использование изделия без отклонения с доработкой',
        )

        # Legacy values remain in choices so existing acts retain readable labels.
        ALLOW = 'ALLOW', 'Пропустить'
        REJECT = 'REJECT', 'Не пропускать'
        RETURN = 'RETURN', 'Вернуть на уточнение'

        @classmethod
        def new_choices(cls):
            return (
                (cls.PROHIBIT_USE, cls.PROHIBIT_USE.label),
                (cls.ALLOW_NO_REWORK, cls.ALLOW_NO_REWORK.label),
                (cls.ALLOW_WITH_REWORK, cls.ALLOW_WITH_REWORK.label),
                (cls.ALLOW_NO_DEVIATION_REWORK, cls.ALLOW_NO_DEVIATION_REWORK.label),
            )

        @classmethod
        def new_values(cls):
            return {choice for choice, _label in cls.new_choices()}

    # Business identifier entered by the user, not the database identity: two
    # acts may legitimately carry the same public number, while `Act.pk` stays
    # the only unique key used by relations, URLs and database records.
    number = models.CharField('Номер акта', max_length=32, blank=True, db_index=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='created_acts',
        verbose_name='Создал',
    )
    customer = models.CharField('Заказчик', max_length=160, blank=True)
    order_number = models.CharField('Номер заказа', max_length=80, blank=True)
    nomenclature = models.CharField('Номенклатура', max_length=240)
    kd_designation = models.CharField('Обозначение по КД', max_length=240, blank=True)
    act_type = models.CharField(
        'Тип акта',
        max_length=32,
        choices=Type.choices,
        default=Type.OPERATIONAL_CONTROL,
    )
    priority = models.ForeignKey(
        Priority,
        on_delete=models.PROTECT,
        verbose_name='Приоритет',
        blank=True,
        null=True,
    )
    status = models.ForeignKey(ActStatus, on_delete=models.PROTECT, verbose_name='Статус')
    # Creation date plus three working days, written once by
    # `calculate_act_due_date()` when the act is created. Nothing
    # recalculates it afterwards — editing a defect never moves it.
    due_date = models.DateField('Срок рассмотрения', blank=True, null=True)
    ko_decision = models.CharField(
        'Решение КО',
        max_length=32,
        choices=KoDecision.choices,
        blank=True,
    )
    ko_comment = models.TextField('Комментарий КО', blank=True)
    ko_decision_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='ko_decided_acts',
        blank=True,
        null=True,
        verbose_name='Решение КО внес',
    )
    ko_decision_at = models.DateTimeField('Дата решения КО', blank=True, null=True)
    # Which КО round the act is in: incremented every time it enters
    # `KO_REVIEW` (sent from ОТК, or returned from ТО). With several КО — one
    # per workshop — each saves the decisions for its own defects, and the act
    # moves on to ТО once every defect carries a decision *of this round*
    # (`ActDefect.ko_round`), so an earlier round's decision never counts.
    ko_round = models.PositiveIntegerField('Раунд решения КО', default=0)
    legacy_combined_to = models.BooleanField(default=False, editable=False)
    to_root_cause = models.TextField('Корневая причина', blank=True)
    to_action_summary = models.TextField('Предлагаемые мероприятия', blank=True)
    to_analysis_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='to_analyzed_acts',
        blank=True,
        null=True,
        verbose_name='Анализ ТО внес',
    )
    to_analysis_at = models.DateTimeField('Дата анализа ТО', blank=True, null=True)
    approved_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='approved_acts',
        blank=True,
        null=True,
        verbose_name='Утвердил',
    )
    approved_at = models.DateTimeField('Дата утверждения', blank=True, null=True)
    closed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='closed_acts',
        blank=True,
        null=True,
        verbose_name='Закрыл',
    )
    closed_at = models.DateTimeField('Дата закрытия', blank=True, null=True)
    closing_comment = models.TextField('Комментарий закрытия', blank=True)
    created_at = models.DateTimeField('Создан', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлен', auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Акт'
        verbose_name_plural = 'Акты'

    def __str__(self):
        return self.number

    @property
    def workflow_status_label(self):
        return stages.status_label(self.status)


class ActDefect(models.Model):
    """The canonical record of one defect, including its workshop-specific data.

    Which fields apply, which are required and which are cleared is decided by
    the workshop profile in `acts/workshops.py`; the constraints below only
    guard the two rules that are already stable.
    """

    class Workshop(models.TextChoices):
        MP_SHOP = 'MP_SHOP', 'Цех МП'
        PIR_SHOP = 'PIR_SHOP', 'Цех ПиР'
        RL_SHOP = 'RL_SHOP', 'Цех РЛ'
        LAB_SHOP = 'LAB_SHOP', 'Лаборатория'
        TR_SHOP = 'TR_SHOP', 'Цех ТР'

    class MpType(models.TextChoices):
        OL = 'OL', 'ОЛ'
        OLS = 'OLS', 'ОЛС'
        OLR = 'OLR', 'ОЛР'
        OLSR = 'OLSR', 'ОЛСР'
        PL = 'PL', 'ПЛ'
        PLS = 'PLS', 'ПЛС'
        PLR = 'PLR', 'ПЛР'
        PLSR = 'PLSR', 'ПЛСР'
        SL = 'SL', 'ШЛ'
        SLS = 'SLS', 'ШЛС'
        SLR = 'SLR', 'ШЛР'
        SLSR = 'SLSR', 'ШЛСР'
        TL = 'TL', 'ТЛ'
        TLS = 'TLS', 'ТЛС'
        TLR = 'TLR', 'ТЛР'
        TLSR = 'TLSR', 'ТЛСР'

    act = models.ForeignKey(
        Act,
        on_delete=models.CASCADE,
        related_name='defects',
        verbose_name='Акт',
    )
    defect_type = models.ForeignKey(
        DefectType,
        on_delete=models.PROTECT,
        verbose_name='Вид дефекта',
    )
    operation = models.ForeignKey(Operation, on_delete=models.PROTECT, blank=True, null=True, verbose_name='Операция')
    mp_type = models.CharField('Тип МП', max_length=4, choices=MpType.choices, blank=True)
    workshop = models.CharField('Цех/поставщик', max_length=32, choices=Workshop.choices, blank=True)
    znp_number = models.CharField('Номер ЗНП', max_length=80, blank=True)
    party_number = models.CharField('Номер партии', max_length=120, blank=True)
    # Not collected by the ПиР workshop, so it stays optional at the database level.
    description = models.TextField('Описание дефекта', blank=True)
    checked_quantity = models.PositiveIntegerField('Проверено продукции', blank=True, null=True)
    nonconforming_quantity = models.PositiveIntegerField('Количество несоответствующей продукции', blank=True, null=True)
    detected_at = models.DateField('Дата обнаружения несоответствия')
    ko_decision = models.CharField('Решение КО', max_length=32, choices=Act.KoDecision.choices, blank=True)
    ko_comment = models.TextField('Комментарий КО', blank=True)
    ko_decision_by = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='ko_decided_defects',
        blank=True,
        null=True,
        verbose_name='Решение КО внес',
    )
    ko_decision_at = models.DateTimeField('Дата решения КО', blank=True, null=True)
    # The КО round (`Act.ko_round`) this decision was made in. 0 — never.
    ko_round = models.PositiveIntegerField('Раунд решения КО', default=0)
    # «Анализ влияния отклонений на качество изделия» — раздел 1 акта, изм.2.
    # Обоснование, которым КО сопровождает разрешающее решение: шесть пунктов
    # чек-листа, три из которых несут собственные значения. Состав, порядок и
    # правило обязательности живут в `acts/quality_impact.py` и только там;
    # здесь — девять явных колонок, потому что чек-лист меняется формальным
    # изменением документа, а не настройкой пользователя, и явные колонки
    # отдают печатной форме, фильтрам и constraint ниже готовые значения.
    #
    # Все девять всегда допускают «не заполнено»: акты, решённые до изм.2, его
    # не заполняли, и требование действует только для новых решений КО —
    # проверяет его `acts.services.apply_ko_decision()`, не база.
    quality_impact_no_interturn_short = models.BooleanField(
        'Риск межвиткового замыкания исключен', default=False,
    )
    quality_impact_em_parameters = models.BooleanField(
        'Электромагнитные параметры проверены', default=False,
    )
    quality_impact_em_value = models.CharField(
        'Электромагнитные параметры, значение', max_length=200, blank=True,
    )
    quality_impact_em_tolerance = models.CharField(
        'Электромагнитные параметры, допуск по КД/ГОСТ', max_length=200, blank=True,
    )
    quality_impact_insulation_margin = models.BooleanField(
        'Расчетный запас по перегреву изоляции достаточен', default=False,
    )
    quality_impact_assembly = models.BooleanField(
        'Собираемость обеспечена', default=False,
    )
    quality_impact_customer_agreed = models.BooleanField(
        'Согласовано с заказчиком', default=False,
    )
    quality_impact_other = models.BooleanField(
        'Другое', default=False,
    )
    quality_impact_other_text = models.TextField(
        'Другое, описание', blank=True,
    )
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлено', auto_now=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Дефект акта'
        verbose_name_plural = 'Дефекты актов'
        constraints = [
            # Only when both are known: either quantity may still be unset.
            models.CheckConstraint(
                condition=(
                    Q(checked_quantity__isnull=True)
                    | Q(nonconforming_quantity__isnull=True)
                    | Q(nonconforming_quantity__lte=F('checked_quantity'))
                ),
                name='act_defect_nonconforming_within_checked',
            ),
            # A ПиР defect never carries МП-only data, whatever a crafted POST
            # or an older row may have contained.
            models.CheckConstraint(
                condition=(
                    ~Q(workshop=PIR_SHOP)
                    | Q(
                        operation__isnull=True,
                        mp_type='',
                        party_number='',
                        description='',
                    )
                ),
                name='act_defect_pir_without_mp_only_data',
            ),
            models.CheckConstraint(
                condition=(
                    ~Q(workshop__in=(RL_SHOP, LAB_SHOP, TR_SHOP))
                    | Q(operation__isnull=True, mp_type='', party_number='')
                ),
                name='act_defect_rl_lab_tr_without_mp_only_data',
            ),
            # Неотмеченный пункт анализа не несёт текста. `quality_impact.
            # normalize()` очищает его на единственном пути записи, поэтому
            # через форму это состояние недостижимо; constraint закрывает
            # всё остальное — админку, миграции данных, ручной SQL — и делает
            # «галочка снята» единственным представлением незаполненного
            # пункта, на которое печатная форма и режим чтения могут опереться.
            models.CheckConstraint(
                condition=(
                    Q(quality_impact_em_parameters=True)
                    | Q(quality_impact_em_value='', quality_impact_em_tolerance='')
                ),
                name='act_defect_em_values_only_when_checked',
            ),
            models.CheckConstraint(
                condition=(
                    Q(quality_impact_other=True) | Q(quality_impact_other_text='')
                ),
                name='act_defect_other_text_only_when_checked',
            ),
        ]

    def __str__(self):
        return f'{self.act.number}: {self.defect_type}'


class ActRootAnalysis(models.Model):
    act = models.ForeignKey(
        Act,
        on_delete=models.CASCADE,
        related_name='root_analyses',
        verbose_name='Акт',
    )
    root_cause = models.TextField('Корневая причина')
    display_order = models.PositiveIntegerField('Порядок отображения', default=0)

    class Meta:
        ordering = ['display_order', 'pk']
        verbose_name = 'Корневая проработка акта'
        verbose_name_plural = 'Корневые проработки актов'

    def __str__(self):
        return f'{self.act.number}: {self.root_cause[:60]}'


class ActCorrectiveAction(models.Model):
    root_analysis = models.ForeignKey(
        ActRootAnalysis,
        on_delete=models.CASCADE,
        related_name='corrective_actions',
        verbose_name='Корневая проработка',
    )
    comment = models.TextField('Корректирующее мероприятие')
    department = models.ForeignKey(Department, on_delete=models.PROTECT, verbose_name='Подразделение')
    due_date = models.DateField('Срок')
    # Execution only, and meaningless below two assignees:
    # `apply_structured_to_analysis()` normalizes it back to False for a single
    # assignee. `default=False` is also what keeps every row stored before this
    # field existed in the shared-task mode it was created under. The
    # corrective action itself stays one row, one entry in «Анализ ТО» and one
    # line in the printed act however its execution is organised.
    split_for_assignees = models.BooleanField(
        'Разбить задачу для исполнителей', default=False
    )
    # Whether the real task this corrective action becomes may only be
    # completed with a file attached. Stored on the corrective action so the
    # answer survives a return from ОТК to ТО and a re-edit of the analysis;
    # the task copies it once, at creation, and never reads it back. Not shown
    # in the approved, read-only «Анализ ТО» table or in the printed act: it
    # controls the generated task, not how the analysis reads.
    requires_attachment = models.BooleanField(
        'Обязательно вложение', default=False
    )
    display_order = models.PositiveIntegerField('Порядок отображения', default=0)

    class Meta:
        ordering = ['display_order', 'pk']
        verbose_name = 'Корректирующее мероприятие'
        verbose_name_plural = 'Корректирующие мероприятия'

    def __str__(self):
        return f'{self.root_analysis.act.number}: {self.comment[:60]}'

    @property
    def task_state_label(self):
        """What the read-only «Анализ ТО» status cell says for this action.

        One corrective action, one cell — whether it produced one shared task
        or one per assignee. A shared action shows that task's own status; a
        split one shows how far the set has got («2 из 5 выполнено»), because
        listing five rows here would turn the analysis table into a task list.
        The individual tasks belong in «Связанные мероприятия», which shows
        every one of them.

        Reads `self.tasks`, so a caller that prefetched it costs no query;
        `Task` is imported lazily because `tasks.models` already imports this
        module.
        """
        tasks = list(self.tasks.all())
        if not tasks:
            return '—'
        if len(tasks) == 1 and tasks[0].individual_assignee_id is None:
            return str(tasks[0].status)
        done = sum(1 for task in tasks if task.status.code == 'COMPLETED')
        return f'{done} из {len(tasks)} выполнено'


class ActCorrectiveActionAssignee(models.Model):
    corrective_action = models.ForeignKey(
        ActCorrectiveAction,
        on_delete=models.CASCADE,
        related_name='assignees',
        verbose_name='Корректирующее мероприятие',
    )
    user = models.ForeignKey(User, on_delete=models.PROTECT, verbose_name='Исполнитель')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['corrective_action', 'user'],
                name='unique_corrective_action_assignee',
            )
        ]
        verbose_name = 'Исполнитель корректирующего мероприятия'
        verbose_name_plural = 'Исполнители корректирующих мероприятий'

    def __str__(self):
        return f'{self.corrective_action}: {self.user}'


class ActHistoryEvent(models.Model):
    class EventType(models.TextChoices):
        CREATED = 'CREATED', 'Акт создан'
        SENT_TO_KO = 'SENT_TO_KO', 'Акт передан в КО'
        KO_DECISION_APPLIED = 'KO_DECISION_APPLIED', 'Решение КО внесено'
        RETURNED_TO_OTK = 'RETURNED_TO_OTK', 'Акт возвращён в ОТК'
        RETURNED_TO_KO = 'RETURNED_TO_KO', 'Акт возвращён в КО'
        RETURNED_TO_TO = 'RETURNED_TO_TO', 'Акт возвращён в ТО'
        APPROVED = 'APPROVED', 'Акт утверждён'
        SENT_TO_TO = 'SENT_TO_TO', 'Акт передан в ТО'
        TO_ANALYSIS_APPLIED = 'TO_ANALYSIS_APPLIED', 'Анализ ТО внесён'
        COMMENT_ADDED = 'COMMENT_ADDED', 'Комментарий добавлен'
        ATTACHMENT_ADDED = 'ATTACHMENT_ADDED', 'Вложение добавлено'
        ATTACHMENT_DELETED = 'ATTACHMENT_DELETED', 'Вложение удалено'
        ACT_EDITED = 'ACT_EDITED', 'Акт отредактирован'
        ACT_CLOSED = 'ACT_CLOSED', 'Акт закрыт'

    act = models.ForeignKey(
        Act,
        on_delete=models.CASCADE,
        related_name='history_events',
        verbose_name='Акт',
    )
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='act_history_events',
        verbose_name='Пользователь',
        blank=True,
        null=True,
    )
    event_type = models.CharField('Тип события', max_length=40, choices=EventType.choices)
    message = models.TextField('Сообщение')
    # «замещает Иванова И. И.» when the actor held the role this step needed
    # only through a `RoleSubstitution`. A snapshot, written with the event and
    # never recomputed: the substitution ends, the account may be renamed, and
    # the act must keep saying on what grounds the step was taken. Empty for
    # everybody acting in their own role.
    substitution_note = models.CharField('Основание (замещение)', max_length=200, blank=True)
    from_status = models.ForeignKey(
        ActStatus,
        on_delete=models.SET_NULL,
        related_name='+',
        verbose_name='Статус до',
        blank=True,
        null=True,
    )
    to_status = models.ForeignKey(
        ActStatus,
        on_delete=models.SET_NULL,
        related_name='+',
        verbose_name='Статус после',
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField('Создано', auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Событие истории акта'
        verbose_name_plural = 'События истории актов'

    @property
    def display_event_title(self):
        # The recorded message identifies older combined events even after a
        # return cleared the act's compatibility flag.
        if self.event_type == self.EventType.KO_DECISION_APPLIED:
            if self.message.startswith('Решение ТО '):
                return 'Решение ТО внесено'
            if self.message.startswith(('Решение по дефекту', 'Решение внесено:')):
                return f'{stages.DECISION} внесено'
        if self.event_type == self.EventType.TO_ANALYSIS_APPLIED:
            if self.message.startswith('Проработка ТО '):
                return 'Проработка ТО внесена'
            if self.message.startswith('Анализ внесён'):
                return f'{stages.ANALYSIS} внесён'
        return self.get_event_type_display()

    def __str__(self):
        return f'{self.act.number}: {self.get_event_type_display()}'


class ActComment(models.Model):
    act = models.ForeignKey(
        Act,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='Акт',
    )
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='act_comments',
        verbose_name='Автор',
        blank=True,
        null=True,
    )
    text = models.TextField('Комментарий')
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлено', auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Комментарий к акту'
        verbose_name_plural = 'Комментарии к актам'

    def __str__(self):
        author = self.author.get_username() if self.author else 'без автора'
        return f'{self.act.number}: {author}'


class ActAttachment(models.Model):
    act = models.ForeignKey(
        Act,
        on_delete=models.CASCADE,
        related_name='attachments',
        verbose_name='Акт',
    )
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name='act_attachments',
        verbose_name='Загрузил',
        blank=True,
        null=True,
    )
    file = models.FileField('Файл', upload_to=act_attachment_upload_to)
    original_name = models.CharField('Исходное имя файла', max_length=255)
    description = models.TextField('Описание', blank=True)
    file_size = models.PositiveIntegerField('Размер файла', default=0)
    content_type = models.CharField('Тип содержимого', max_length=120, blank=True)
    uploaded_at = models.DateTimeField('Загружено', auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']
        verbose_name = 'Вложение акта'
        verbose_name_plural = 'Вложения актов'

    def __str__(self):
        return f'{self.act.number}: {self.original_name}'


class ActWorkflowRouting(models.Model):
    """The one installation-wide switch and revision for named act routing."""

    enabled = models.BooleanField('Именные назначения включены', default=False)
    revision = models.PositiveIntegerField(default=0, editable=False)
    updated_at = models.DateTimeField('Обновлено', auto_now=True)

    class Meta:
        verbose_name = 'Ответственные за проработку актов'
        verbose_name_plural = 'Ответственные за проработку актов'
        constraints = [
            models.CheckConstraint(condition=models.Q(pk=1), name='act_workflow_routing_singleton'),
        ]

    def __str__(self):
        return 'Ответственные за проработку актов'


class ActWorkflowResponsibility(models.Model):
    class Scope(models.TextChoices):
        KO_MP = 'KO_MP', f'{stages.DECISION} · МП'
        KO_PIR = 'KO_PIR', f'{stages.DECISION} · ПиР'
        KO_RL = 'KO_RL', f'{stages.DECISION} · РЛ'
        KO_LAB = 'KO_LAB', f'{stages.DECISION} · Лаборатория'
        KO_TR = 'KO_TR', f'{stages.DECISION} · ТР'
        KO_LEGACY = 'KO_LEGACY', f'{stages.DECISION} · прочие дефекты смешанных и старых актов'
        TO_MP = 'TO_MP', f'{stages.ANALYSIS} · МП'
        TO_PIR = 'TO_PIR', f'{stages.ANALYSIS} · ПиР'
        TO_RL = 'TO_RL', f'{stages.ANALYSIS} · РЛ'
        TO_LAB = 'TO_LAB', f'{stages.ANALYSIS} · Лаборатория'
        TO_TR = 'TO_TR', f'{stages.ANALYSIS} · ТР'
        TO_MIXED = 'TO_MIXED', f'{stages.ANALYSIS} · смешанные и старые акты'
        OTK_REWORK = 'OTK_REWORK', stages.REWORK
        OTK_REVIEW = 'OTK_REVIEW', stages.REVIEW
        JOURNAL_LAB = 'JOURNAL_LAB', 'Журнал · Лаборатория'

    scope = models.CharField('Область работы', max_length=16, choices=Scope.choices)
    profile = models.ForeignKey(
        'accounts.UserProfile', on_delete=models.PROTECT,
        related_name='act_workflow_responsibilities', verbose_name='Сотрудник',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['scope', 'profile'], name='unique_act_workflow_responsibility'),
            models.CheckConstraint(
                condition=models.Q(scope__in=[
                    'KO_MP', 'KO_PIR', 'KO_RL', 'KO_LAB', 'KO_TR', 'KO_LEGACY', 'TO_MP', 'TO_PIR',
                    'TO_RL', 'TO_LAB', 'TO_TR', 'TO_MIXED', 'OTK_REWORK', 'OTK_REVIEW', 'JOURNAL_LAB',
                ]),
                name='known_act_workflow_responsibility_scope',
            ),
        ]
