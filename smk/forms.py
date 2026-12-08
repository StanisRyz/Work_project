"""Parsing and validation of the one structured form the СМК page posts.

Two repeatable blocks — выявленные несоответствия and корректирующие
мероприятия, the latter with its own repeatable assignee rows — so a
`ModelForm` per block would need formsets and still could not express the rule
that crosses them. This does what `protocols.forms.ProtocolDraftForm` does: it
reads the flat `POST`, rebuilds the rows for re-rendering with their errors,
and hands the service a fully resolved structure.

Every existing finding and measure carries its primary key through the form in
a hidden `-id` field. That identity is what lets `update_smk_source()` compare
a мероприятие with itself before and after the edit and regenerate only the
tasks that really changed — row order alone would not survive a row being added
or removed above it. Ids are resolved against the record being edited; a foreign or stale id
requires a fresh copy of the form.

Nothing here writes to the database, and nothing here decides permissions.
"""

from datetime import date
from itertools import zip_longest
from uuid import UUID, uuid4

from django import forms

from django.contrib.auth.models import User

from accounts.models import Department

from .models import SmkActionDesign, SmkSource


# An audit record, not a bulk import: this cap only stops an absurd or forged
# `TOTAL_FORMS` from turning into thousands of queries. The same number
# `protocols.forms` uses, for the same reason.
MAX_ROWS = 60


class SmkSourceForm:
    """Validates the whole СМК record submitted from the creation page.

    The same form serves the correction page: passing `instance` fills the
    unbound rows from the record as it currently reads. Validation is
    shared by both entry points. An edit also preserves any finding whose
    development task already exists.
    """

    finding_limit = MAX_ROWS

    def __init__(self, data=None, instance=None):
        self.data = data
        self.instance = instance
        self.is_bound = data is not None
        self.non_field_errors = []
        self.cleaned = None
        self._valid = None
        self.submission_key = data.get('submission_key', '') if self.is_bound else str(uuid4())
        self.source_version = (
            data.get('source_version', '') if self.is_bound
            else instance.updated_at.isoformat() if instance else ''
        )
        self.origin = ''
        self.origin_error = ''
        self.audit_date = ''
        self.audit_date_error = ''
        self.department = ''
        self.department_error = ''
        self.non_conformity_rows = []
        self.action_rows = []
        self.action_limit = MAX_ROWS
        if not self.is_bound:
            if instance is not None:
                self._load_instance(instance)
            else:
                self.non_conformity_rows = [self._empty_non_conformity_row(0)]
                self.action_rows = [self._empty_action_row(0)]

    # ------------------------------------------------------------------ initial

    def _load_instance(self, source):
        """Fill the rows from the record as it reads *now*.

        Only the current findings and measures — a superseded set belongs to
        the cancelled tasks that answer it, and re-offering it for editing
        would resurrect wording the record has already left behind.

        The measure's «связано с несоответствием» is written as the finding's
        *row index*, never its primary key, because that is what the template,
        `smk_form.js` and `_clean_actions()` all speak: the browser renumbers
        rows freely, and an id would stop meaning anything the moment one was
        added or removed.
        """
        self.origin = source.origin
        self.audit_date = source.audit_date.isoformat() if source.audit_date else ''
        # Empty for a record written before «Отделение» existed, which is
        # exactly the correction this field is filled in by: the page then
        # asks for it like any other required answer.
        self.department = str(source.department_id or '')
        designs = self._designs()
        protected = {design.finding_id for design in designs}
        positions = {}
        for index, finding in enumerate(source.current_non_conformities):
            positions[finding.pk] = index
            self.non_conformity_rows.append({
                'index': index, 'id': str(finding.pk), 'text': finding.text,
                'locked': finding.pk in protected, 'errors': {},
            })
        if not self.non_conformity_rows:
            self.non_conformity_rows.append(self._empty_non_conformity_row(0))

        rows = []
        actions = source.current_actions.filter(design__isnull=True).prefetch_related('assignees__user__userprofile')
        for action in actions:
            position = positions.get(action.non_conformity_id)
            rows.append((action.display_order, {
                'id': str(action.pk),
                'text': action.task_text,
                'due_date': action.due_date.isoformat(),
                'non_conformity': '' if position is None else str(position),
                'split_for_assignees': action.split_for_assignees,
                'assignees': [
                    {
                        'user': str(item.user_id),
                        'department': str(getattr(getattr(item.user, 'userprofile', None), 'department_id', '') or ''),
                    }
                    for item in action.assignees.all()
                ] or [{'user': '', 'department': ''}],
                'errors': {},
            }))
        rows.extend((design.display_order, {
            'design_id': str(design.pk), 'design_task': design.task, 'result': design.result,
            'non_conformity': str(positions[design.finding_id]), 'errors': {},
        }) for design in designs)
        self.action_limit = max(MAX_ROWS, len(rows))
        self.action_rows = [dict(row, index=index) for index, (_, row) in enumerate(sorted(rows, key=lambda pair: pair[0]))]
        if not self.action_rows:
            self.action_rows.append(self._empty_action_row(0))

    def _designs(self):
        if self.instance is None:
            return []
        return list(SmkActionDesign.objects.filter(finding__source=self.instance).select_related(
            'finding', 'result', 'task__status', 'task__individual_assignee',
        ))

    @staticmethod
    def _empty_non_conformity_row(index):
        return {'index': index, 'id': '', 'text': '', 'errors': {}}

    @staticmethod
    def _empty_action_row(index):
        return {
            'index': index,
            'id': '',
            'text': '',
            'due_date': '',
            'non_conformity': '',
            'split_for_assignees': False,
            'assignees': [{'user': '', 'department': ''}],
            'errors': {},
        }

    @property
    def origin_choices(self):
        return SmkSource.Origin.choices

    # ---------------------------------------------------------------- validation

    def is_valid(self):
        if self._valid is not None:
            return self._valid
        if not self.is_bound:
            self._valid = False
            return False

        self._departments = {
            department.pk: department
            for department in Department.objects.filter(is_active=True)
        }
        self._users = {
            user.pk: user
            for user in User.objects.filter(
                is_active=True, userprofile__is_active=True
            ).select_related('userprofile')
        }
        self._known_non_conformity_ids = set()
        self._known_action_ids = set()
        self._known_designs = {design.pk: design for design in self._designs()}
        self._protected_findings = {design.finding_id: design.finding for design in self._known_designs.values()}
        if self.instance is not None:
            self._known_non_conformity_ids = set(self.instance.current_non_conformities.values_list('pk', flat=True))
            self._known_action_ids = set(self.instance.current_actions.filter(design__isnull=True).values_list('pk', flat=True))
            # Before the migration, design assignments occupied finding rows.
            # A larger legacy record remains editable within its existing size.
            self.action_limit = max(MAX_ROWS, len(self._known_action_ids) + len(self._known_designs))
        if any(
            key.startswith('nonconformities-') and key.endswith('-delegate') and '1' in self._getlist(key)
            for key in self.data
        ):
            self.non_field_errors.append('Поручение на разработку перенесено в строку КМ. Откройте форму заново.')

        origin = self._clean_origin()
        audit_date = self._clean_audit_date()
        department = self._clean_department()
        # The findings are cleaned first because a measure may name one of
        # them: `_clean_actions()` resolves that name against the rows this
        # very request kept, never against what is stored.
        non_conformities = self._clean_non_conformities()
        actions = self._clean_actions(non_conformities)
        submission_key = None
        if self.instance is None and (self.submission_key or any(row.get('design_author') for row in actions)):
            try:
                submission_key = UUID(self.submission_key)
            except ValueError:
                self.non_field_errors.append('Форма устарела. Откройте форму создания записи заново.')

        self._valid = (
            not self.non_field_errors
            and not self.origin_error
            and not self.audit_date_error
            and not self.department_error
            and not any(
                row['errors']
                for row in (*self.non_conformity_rows, *self.action_rows)
            )
        )
        if self._valid:
            self.cleaned = {
                'origin': origin,
                'audit_date': audit_date,
                'department': department,
                'non_conformities': non_conformities,
                'actions': actions,
                'submission_key': submission_key,
            }
        return self._valid

    def _clean_origin(self):
        self.origin = self.data.get('origin', '').strip()
        if self.origin not in SmkSource.Origin.values:
            self.origin_error = 'Выберите источник.'
            return ''
        return self.origin

    def _clean_audit_date(self):
        """When the audit happened — required, and never `created_at`."""
        self.audit_date = self.data.get('audit_date', '').strip()
        try:
            return date.fromisoformat(self.audit_date)
        except (TypeError, ValueError):
            self.audit_date_error = 'Укажите дату аудита.'
            return None

    def _clean_department(self):
        """Which подразделение the audit looked at — required, and its own.

        Resolved against the active departments already loaded for the
        assignee rows, so an inactive or invented one is refused here rather
        than reaching the record. It restricts nothing else: no measure and no
        исполнитель is checked against it.
        """
        self.department = self.data.get('department', '').strip()
        department = self._department(self.department)
        if department is None:
            self.department_error = 'Выберите отделение.'
        return department

    def _clean_non_conformities(self):
        cleaned = []
        self._kept_non_conformities = {}
        seen = set()
        for index in range(self._count('nonconformities')):
            prefix = f'nonconformities-{index}'
            row = {
                'index': index,
                'id': self.data.get(f'{prefix}-id', '').strip(),
                'text': self.data.get(f'{prefix}-text', '').strip(),
                'errors': {},
            }
            finding_id = self._read_id(row['id'], self._known_non_conformity_ids, seen, row)
            protected = self._protected_findings.get(finding_id)
            if protected:
                row['locked'] = True
                if row['text'] != protected.text:
                    row['errors']['text'] = 'Несоответствие с назначенной разработкой изменить нельзя.'
                    row['text'] = protected.text
            self.non_conformity_rows.append(row)
            if row['text']:
                self._kept_non_conformities[index] = len(cleaned)
                cleaned.append({'id': finding_id, 'text': row['text']})
        if not self._protected_findings.keys() <= seen:
            self.non_field_errors.append('Несоответствие с назначенной разработкой удалить нельзя. Обновите страницу.')
        if not self.non_conformity_rows:
            self.non_conformity_rows.append(self._empty_non_conformity_row(0))
        if not cleaned:
            self.non_conformity_rows[0]['errors']['text'] = 'Добавьте хотя бы одно выявленное несоответствие.'
        return cleaned

    def _clean_actions(self, non_conformities):
        cleaned = []
        seen_actions = set()
        seen_designs = set()
        for index in range(self._count('actions')):
            prefix = f'actions-{index}'
            users = self._getlist(f'{prefix}-assignees')
            departments = self._getlist(f'{prefix}-assignee_departments')
            mode = self.data.get(f'{prefix}-delegate', '')
            row = {
                'index': index,
                'id': self.data.get(f'{prefix}-id', '').strip(),
                'design_id': self.data.get(f'{prefix}-design_id', '').strip(),
                'delegate': mode == '1',
                'author': self.data.get(f'{prefix}-design_author', '').strip(),
                'author_department': self.data.get(f'{prefix}-design_department', '').strip(),
                'text': self.data.get(f'{prefix}-text', '').strip(),
                'due_date': self.data.get(f'{prefix}-due_date', '').strip(),
                'non_conformity': self.data.get(f'{prefix}-non_conformity', '').strip(),
                'split_for_assignees': bool(self.data.get(f'{prefix}-split_for_assignees')),
                'assignees': [
                    {'user': user, 'department': department}
                    for user, department in zip_longest(users, departments, fillvalue='')
                ],
                'errors': {},
            }
            self.action_rows.append(row)
            manual = any((row['text'], row['due_date'], row['split_for_assignees'], any(users), any(departments)))
            if not any((manual, row['id'], row['design_id'], mode, row['author'], row['author_department'])):
                continue
            action_id = self._read_id(row['id'], self._known_action_ids, seen_actions, row)
            design_id = self._read_id(row['design_id'], self._known_designs, seen_designs, row)
            if mode not in ('', '1'):
                row['errors']['identity'] = 'Выберите режим мероприятия заново.'
            position = self._action_finding(row, required=bool(row['delegate'] or row['design_id']))
            if design_id is not None:
                design = self._known_designs[design_id]
                row.update(design_task=design.task, result=design.result)
                if (
                    row['id'] or mode or manual or row['author'] or row['author_department']
                    or position is None or non_conformities[position]['id'] != design.finding_id
                ):
                    row['errors']['identity'] = 'Выданное поручение нельзя изменить. Обновите страницу.'
                entry = {'id': None, 'design_id': design_id, 'non_conformity': position}
            elif row['delegate']:
                if row['id'] or manual:
                    row['errors']['identity'] = 'Для поручения выберите новую строку и оставьте поля исполнения пустыми.'
                author = self._user(row['author'])
                department = self._department(row['author_department'])
                if author is None or department is None or author.userprofile.department_id != department.pk:
                    row['errors']['author'] = 'Выберите активного сотрудника в указанном подразделении.'
                entry = {
                    'id': None, 'non_conformity': position, 'design_author': author, 'department': department,
                }
            else:
                if row['author'] or row['author_department']:
                    row['errors']['author'] = 'Отметьте разработку КМ или очистите поля разработчика.'
                entry = self._clean_manual_action(row, users, departments, action_id, position)
            if not row['errors']:
                cleaned.append(entry)

        if seen_designs != self._known_designs.keys():
            self.non_field_errors.append('Выданное поручение нельзя удалить. Обновите страницу.')
        if not self.action_rows:
            self.action_rows.append(self._empty_action_row(0))
        if not cleaned and not any(row['errors'] for row in self.action_rows):
            self.action_rows[0]['errors']['text'] = 'Добавьте хотя бы одно корректирующее мероприятие.'
        return cleaned

    def _action_finding(self, row, *, required):
        value = row['non_conformity']
        if value:
            try:
                return self._kept_non_conformities[int(value)]
            except (KeyError, ValueError):
                row['errors']['non_conformity'] = 'Выберите несоответствие из добавленных выше.'
        elif required:
            row['errors']['non_conformity'] = 'Выберите несоответствие для разработки КМ.'
        return None

    def _clean_manual_action(self, row, users, departments, action_id, position):
        if not row['text']:
            row['errors']['text'] = 'Укажите корректирующее мероприятие.'
        due_date = None
        try:
            due_date = date.fromisoformat(row['due_date'])
        except ValueError:
            row['errors']['due_date'] = 'Выберите срок.'
        assignees = []
        department = None
        if len(users) != len(departments):
            row['errors']['assignees'] = 'Для каждого исполнителя выберите подразделение.'
        elif not users:
            row['errors']['assignees'] = 'Выберите хотя бы одного исполнителя.'
        else:
            seen = set()
            for user_value, department_value in zip(users, departments):
                assignee = self._user(user_value)
                assignee_department = self._department(department_value)
                if assignee is None:
                    row['errors']['assignees'] = 'Выберите активных сотрудников.'
                    continue
                if assignee.pk in seen:
                    row['errors']['assignees'] = 'Исполнители не должны повторяться.'
                    continue
                if assignee_department is None or assignee.userprofile.department_id != assignee_department.pk:
                    row['errors']['assignees'] = 'Исполнитель должен относиться к выбранному подразделению.'
                    continue
                seen.add(assignee.pk)
                assignees.append(assignee)
                if department is None:
                    department = assignee_department
        return {
            'id': action_id, 'text': row['text'], 'department': department, 'due_date': due_date,
            'non_conformity': position, 'assignees': assignees,
            'split_for_assignees': row['split_for_assignees'] and len(assignees) > 1,
        }

    # ------------------------------------------------------------------ helpers

    def _count(self, block):
        try:
            value = int(self.data.get(f'{block}-TOTAL_FORMS', ''))
        except (TypeError, ValueError):
            self.non_field_errors.append('Форма повреждена, обновите страницу.')
            return 0
        maximum = self.action_limit if block == 'actions' else MAX_ROWS
        if value < 0 or value > maximum:
            self.non_field_errors.append('Превышено допустимое количество строк.')
            return 0
        return value

    @staticmethod
    def _read_id(value, known, seen, row):
        if not value:
            return None
        pk = int(value) if value.isascii() and value.isdecimal() and len(value) <= 19 else None
        if pk not in known or pk in seen:
            row['errors']['identity'] = 'Некорректная ссылка на строку. Обновите страницу.'
            return None
        seen.add(pk)
        return pk

    def _department(self, value):
        try:
            return self._departments.get(int(value))
        except (TypeError, ValueError):
            return None

    def _user(self, value):
        try:
            return self._users.get(int(value))
        except (TypeError, ValueError):
            return None

    def _getlist(self, key):
        if hasattr(self.data, 'getlist'):
            return [value.strip() for value in self.data.getlist(key)]
        value = self.data.get(key, [])
        if isinstance(value, (list, tuple)):
            return [str(item).strip() for item in value]
        return [value.strip()] if value else []


class SmkDesignForm(forms.Form):
    text = forms.CharField(label='Описание корректирующего мероприятия', widget=forms.Textarea(
        attrs={'rows': 3, 'placeholder': 'Опишите, что нужно сделать'},
    ))
    due_date = forms.DateField(
        label='Срок исполнения мероприятия',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
    )

    def __init__(self, *args, author, **kwargs):
        super().__init__(*args, **kwargs)
        self.author = author
        users = self.data.getlist('extra_users') if self.is_bound else []
        departments = self.data.getlist('extra_departments') if self.is_bound else []
        self.assignee_rows = [
            {'user': user, 'department': department}
            for user, department in zip(users, departments)
        ][:MAX_ROWS] or [{'user': '', 'department': ''}]
        self.extra_values = (users, departments)

    def clean(self):
        cleaned = super().clean()
        users, departments = self.extra_values
        if len(users) != len(departments) or len(users) > MAX_ROWS:
            raise forms.ValidationError('Проверьте список дополнительных исполнителей.')
        pairs = [(user, department) for user, department in zip(users, departments) if user or department]
        if any(not user.isascii() or not user.isdecimal() or len(user) > 18 for user, _ in pairs):
            raise forms.ValidationError('Для каждого дополнительного исполнителя выберите сотрудника и подразделение.')
        employees = {
            str(user.pk): user for user in User.objects.filter(
                pk__in=[user for user, _ in pairs], is_active=True,
                userprofile__is_active=True, userprofile__department__is_active=True,
            ).select_related('userprofile__department')
        }
        assignees = [self.author]
        seen = {self.author.pk}
        for value, department in pairs:
            user = employees.get(value)
            if user is None or str(user.userprofile.department_id) != department:
                raise forms.ValidationError('Выберите активных сотрудников в указанных подразделениях.')
            if user.pk in seen:
                raise forms.ValidationError('Исполнители не должны повторяться. Автор уже добавлен.')
            assignees.append(user)
            seen.add(user.pk)
        cleaned['assignees'] = assignees
        return cleaned
