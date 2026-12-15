import json
from datetime import date, datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department, UserProfile
from acts.models import Act, ActDefect, ActHistoryEvent
from acts.selectors import build_act_statistics_state
from acts.services import apply_ko_decision, apply_structured_to_analysis, send_to_ko
from references.models import ActStatus, DefectType


class ActStatisticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_references', stdout=StringIO())
        cls.url = reverse('acts:statistics')
        cls.midnight = timezone.make_aware(datetime(2026, 5, 14))
        cls.day = {'start': '2026-05-14', 'end': '2026-05-14'}
        cls.department = Department.objects.create(name='Статистика', code='STATS')
        for name, role in (('otk', UserProfile.Role.OTK), ('rl', UserProfile.Role.TO_RL)):
            user = User.objects.create_user(name)
            user.userprofile.role = role
            user.userprofile.department = cls.department
            user.userprofile.save()
            setattr(cls, name, user)

    def act(self, when=None, status='CREATED_OTK'):
        act = Act.objects.create(created_by=self.otk, nomenclature='Изделие',
                                 status=ActStatus.objects.get(code=status))
        if when:
            Act.objects.filter(pk=act.pk).update(created_at=when)
        return act

    def defect(self, act, workshop, code='SIZE_NONCONFORMITY'):
        return ActDefect.objects.create(
            act=act, workshop=workshop, defect_type=DefectType.objects.get(code=code),
            detected_at=date(2025, 1, 1), checked_quantity=50, nonconforming_quantity=12,
        )

    def event(self, act, kind, when):
        event = ActHistoryEvent.objects.create(act=act, event_type=kind)
        ActHistoryEvent.objects.filter(pk=event.pk).update(created_at=when)

    def test_calendar_presets_and_empty_registry(self):
        today = date(2026, 5, 14)
        with patch('acts.selectors.timezone.localdate', return_value=today):
            for preset, first_month in [('year', 1), ('quarter', 4), ('month', 5), ('unknown', 5)]:
                state = build_act_statistics_state(self.otk, {'period': preset})
                self.assertEqual(state['period']['start'], date(2026, first_month, 1))
                self.assertEqual(state['period']['end'], today)
                stats = state['stats']
                self.assertEqual([stats[k] for k in ('created', 'decisions', 'analyses')], [0, 0, 0])
                self.assertEqual([shop['act_count'] for shop in stats['workshops']], [0, 0, 0])

    def test_invalid_period_does_not_silently_count_all_acts(self):
        for params in [
            {'start': '2026-05-14'}, {'end': '2026-05-14'},
            {'start': '2026-02-30', 'end': '2026-05-14'},
            {'start': '2026-05-15', 'end': '2026-05-14'},
            {'start': '2026-05-15', 'end': '9999-12-31'},
        ]:
            state = build_act_statistics_state(self.otk, params)
            self.assertTrue(state['period']['error'])
            self.assertFalse(state['stats'])

    def test_independent_local_dates_and_repeated_events(self):
        before = self.midnight - timedelta(microseconds=1)
        after = self.midnight + timedelta(days=1)
        last = after - timedelta(microseconds=1)
        older = self.act(before, 'ARCHIVED')
        self.act(self.midnight)
        self.act(last)
        self.act(after)
        for when in (before, self.midnight, last, after):
            self.event(older, 'KO_DECISION_APPLIED', when)
            self.event(older, 'TO_ANALYSIS_APPLIED', when)
        self.event(older, 'ACT_EDITED', last)
        stats = build_act_statistics_state(self.otk, self.day)['stats']
        self.assertEqual(stats['created'], 2)
        self.assertEqual((stats['decisions'], stats['decided_acts']), (2, 1))
        self.assertEqual((stats['analyses'], stats['analysed_acts']), (2, 1))
        self.assertEqual(stats['workshops'][-1], {
            'label': 'Цех не указан', 'act_count': 2, 'defect_count': 0, 'defects': [],
        })

    def test_workshops_count_distinct_acts_and_defect_rows_by_type(self):
        mixed = self.act(self.midnight, 'ARCHIVED')
        self.defect(mixed, 'MP_SHOP')
        self.defect(mixed, 'MP_SHOP')
        self.defect(mixed, 'MP_SHOP', 'DEFORMATION')
        self.defect(mixed, 'PIR_SHOP')
        self.defect(self.act(self.midnight), 'PIR_SHOP')
        self.defect(self.act(self.midnight - timedelta(days=1)), 'RL_SHOP')
        stats = build_act_statistics_state(self.otk, self.day)['stats']
        self.assertEqual(stats['created'], 2)
        mp, pir, rl = stats['workshops']
        self.assertEqual((mp['act_count'], mp['defect_count']), (1, 3))
        self.assertEqual(mp['defects'], [
            {'label': DefectType.objects.get(code=code).name, 'count': count}
            for code, count in [('SIZE_NONCONFORMITY', 2), ('DEFORMATION', 1)]
        ])
        self.assertEqual((pir['act_count'], pir['defect_count']), (2, 2))
        self.assertEqual((rl['act_count'], rl['defects']), (0, []))

    def test_several_rl_decisions_and_one_analysis_with_multiple_causes(self):
        act = self.act()
        for _ in range(2):
            self.defect(act, 'RL_SHOP')
        act = send_to_ko(act, self.otk)
        decisions = [
            (defect, Act.KoDecision.ALLOW_NO_DEVIATION_REWORK, 'Обработать', {})
            for defect in act.defects.all()
        ]
        act = apply_ko_decision(act, self.rl, decisions)
        apply_structured_to_analysis(act, self.rl, [
            {'root_cause': cause, 'actions': [{
                'comment': 'Устранить', 'department': self.department,
                'due_date': timezone.localdate(), 'assignees': [self.rl],
            }]} for cause in ('Износ', 'Перегрев')
        ])
        stats = build_act_statistics_state(self.rl, {})['stats']
        self.assertEqual((stats['decisions'], stats['decided_acts']), (2, 1))
        self.assertEqual((stats['analyses'], stats['analysed_acts']), (1, 1))

    def test_get_only_and_readable_acts_including_archive(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.rl)
        self.assertEqual(self.client.post(self.url).status_code, 405)
        for workshop, status in [('MP_SHOP', 'CREATED_OTK'), ('RL_SHOP', 'ARCHIVED')]:
            act = self.act(self.midnight, status)
            self.defect(act, workshop)
            self.event(act, 'KO_DECISION_APPLIED', self.midnight)
            self.event(act, 'TO_ANALYSIS_APPLIED', self.midnight)
        response = self.client.get(self.url, {**self.day, 'user': self.otk.pk})
        self.assertTemplateUsed(response, 'acts/statistics.html')
        self.assertEqual(response.context['scope'], 'statistics')
        stats = response.context['stats']
        self.assertEqual([stats[k] for k in ('created', 'decisions', 'analyses')], [1, 1, 1])
        self.assertEqual([shop['defect_count'] for shop in stats['workshops']], [0, 0, 1])
        charts = stats['charts']
        self.assertEqual(charts['distribution'], [{'label': 'Цех РЛ', 'count': 1}])
        self.assertEqual(charts['top_defects'][0]['count'], 1)
        self.assertEqual(charts['points'], [
            {'label': '14.05.2026', 'created': 1, 'decisions': 1, 'analyses': 1},
        ])

    def test_chart_period_comparison_and_zeros_only_for_readable_data(self):
        params = {'start': '2026-05-14', 'end': '2026-05-16'}
        previous = self.midnight - timedelta(days=3)
        visible = self.act(previous, 'ARCHIVED')
        self.defect(visible, 'RL_SHOP')
        hidden = self.act(previous)
        self.defect(hidden, 'MP_SHOP')
        self.event(hidden, 'TO_ANALYSIS_APPLIED', previous)
        self.event(visible, 'TO_ANALYSIS_APPLIED', previous)
        self.event(visible, 'TO_ANALYSIS_APPLIED', previous - timedelta(microseconds=1))
        self.event(visible, 'KO_DECISION_APPLIED', self.midnight - timedelta(microseconds=1))
        self.event(visible, 'KO_DECISION_APPLIED', self.midnight)
        for _ in range(2):
            self.event(visible, 'TO_ANALYSIS_APPLIED', self.midnight + timedelta(days=2))
        self.event(visible, 'TO_ANALYSIS_APPLIED', self.midnight + timedelta(days=3))
        charts = build_act_statistics_state(self.rl, params)['stats']['charts']
        self.assertEqual(json.loads(json.dumps(charts)), charts)
        self.assertEqual(charts['previous'], {
            'start': '11.05.2026', 'end': '13.05.2026', 'created': 1, 'decisions': 1, 'analyses': 1,
        })
        self.assertEqual(charts['points'], [
            {'label': '14.05.2026', 'created': 0, 'decisions': 1, 'analyses': 0},
            {'label': '15.05.2026', 'created': 0, 'decisions': 0, 'analyses': 0},
            {'label': '16.05.2026', 'created': 0, 'decisions': 0, 'analyses': 2},
        ])
        self.assertEqual(charts['distribution'], [])
        self.assertEqual(charts['top_defects'], [])

    def test_distribution_counts_each_act_once_and_ranks_ten_types_across_shops(self):
        mixed = self.act(self.midnight)
        single = self.act(self.midnight)
        self.act(self.midnight)
        for workshop in ('PIR_SHOP', 'MP_SHOP', 'MP_SHOP'):
            self.defect(mixed, workshop)
        for code in DefectType.objects.exclude(code='SIZE_NONCONFORMITY').values_list('code', flat=True)[:11]:
            self.defect(single, 'MP_SHOP', code)
        stats = build_act_statistics_state(self.otk, self.day)['stats']
        self.assertEqual(stats['charts']['distribution'], [
            {'label': 'Цех МП', 'count': 1},
            {'label': 'Несколько цехов', 'count': 1},
            {'label': 'Цех не указан', 'count': 1},
        ])
        self.assertEqual(sum(row['count'] for row in stats['charts']['distribution']), stats['created'])
        top = stats['charts']['top_defects']
        self.assertEqual(len(top), 10)
        self.assertEqual(top[0], {'label': DefectType.objects.get(code='SIZE_NONCONFORMITY').name, 'count': 3})

    def test_calendar_intervals_keep_partial_edges_and_limit_long_ranges(self):
        for start, end, unit, first, last in [
            ('2026-05-14', '2026-06-16', 'неделя', '14.05.2026–17.05.2026', '15.06.2026–16.06.2026'),
            ('2025-12-31', '2026-12-31', 'месяц', '31.12.2025', '12.2026'),
            ('2020-01-01', '2026-12-31', 'год', '2020', '2026'),
            ('1900-01-01', '1999-12-31', 'год', '1900–1903', '1996–1999'),
        ]:
            with self.subTest(unit=unit, start=start):
                act = self.act(timezone.make_aware(datetime.fromisoformat(start)))
                self.event(act, 'TO_ANALYSIS_APPLIED', timezone.make_aware(datetime.fromisoformat(end)))
                stats = build_act_statistics_state(self.otk, {'start': start, 'end': end})['stats']
                points = stats['charts']['points']
                self.assertEqual(stats['charts']['unit'], unit)
                self.assertLessEqual(len(points), 32)
                self.assertEqual((points[0]['label'], points[-1]['label']), (first, last))
                self.assertEqual(points[0]['created'], 1)
                self.assertGreaterEqual(points[-1]['analyses'], 1)
                self.assertEqual(sum(p['analyses'] for p in points), stats['analyses'])
        self.assertIsNone(build_act_statistics_state(
            self.otk, {'start': '0002-01-01', 'end': '2026-05-14'}
        )['stats']['charts']['previous'])

    def test_query_count_is_independent_of_intervals_and_defects(self):
        build_act_statistics_state(self.otk, self.day)
        with CaptureQueriesContext(connection) as short:
            build_act_statistics_state(self.otk, self.day)
        for _ in range(4):
            act = self.act(self.midnight)
            self.defect(act, 'MP_SHOP')
            self.event(act, 'KO_DECISION_APPLIED', self.midnight)
        with CaptureQueriesContext(connection) as long:
            build_act_statistics_state(self.otk, {'start': '2024-01-01', 'end': '2026-12-31'})
        self.assertEqual(len(short), len(long))
        self.assertLessEqual(len(long), 20)
