from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Event

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission, User
from django.core.management import call_command
from django.db import connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department, RoleSubstitution, UserProfile
from acts import routing, workshops
from acts.models import Act, ActDefect, ActWorkflowResponsibility, ActWorkflowRouting
from acts.permissions import (
    can_apply_ko_decision, can_create_act, can_view_act, get_all_visible_acts_queryset,
    get_visible_acts_queryset,
)
from acts.routing_admin import save_act_routing
from acts.services import ActWorkflowError, apply_ko_decision, send_to_ko
from notifications.models import Notification
from references.models import ActStatus, DefectType, Operation
from tasks.models import Task

from notifications.services import get_comment_participants
from tasks.services import add_substitute_to_open_act_workflow_tasks


DECISION = Act.KoDecision.ALLOW_NO_DEVIATION_REWORK


def employee(username, *, role='', staff=False, department=None):
    user = User.objects.create_user(username, is_staff=staff)
    profile = user.userprofile
    profile.role = role
    profile.department = department
    profile.save()
    return user


def make_act(author, *workshop_codes, status='CREATED_OTK', number='УЧ-001'):
    act = Act.objects.create(
        number=number, created_by=author, status=ActStatus.objects.get(code=status),
        nomenclature='Учебный магнитопровод', due_date=timezone.localdate(),
    )
    defect_type = DefectType.objects.get(code='SIZE_NONCONFORMITY')
    for index, code in enumerate(workshop_codes, 1):
        options = {}
        if code == workshops.MP_SHOP:
            options = {'mp_type': 'OL', 'party_number': '42',
                       'operation': Operation.objects.get(code='NAVIVKA')}
        ActDefect.objects.create(
            act=act, workshop=code, defect_type=defect_type, znp_number=f'123-{index}',
            checked_quantity=10, nonconforming_quantity=2, detected_at=timezone.localdate(),
            description='Дефект кромки' if code != workshops.PIR_SHOP else '',
            **options,
        )
    return act


def decision_post(defects):
    data = {'form-TOTAL_FORMS': len(defects), 'form-INITIAL_FORMS': len(defects),
            'form-MIN_NUM_FORMS': '0', 'form-MAX_NUM_FORMS': '1000'}
    for index, defect in enumerate(defects):
        data.update({
            f'form-{index}-id': defect.pk, f'form-{index}-ko_decision': DECISION,
            f'form-{index}-ko_comment': 'Проверочная маркировка',
        })
    return data


def analysis_post(assignee, *, defects=()):
    return {
        'action': 'send_to_otk', 'root-TOTAL_FORMS': '1',
        'root-0-root_cause': 'Учебная причина',
        'root-0-actions-TOTAL_FORMS': '1',
        'root-0-actions-0-comment': 'Проверить инструмент',
        'root-0-actions-0-department': assignee.userprofile.department_id,
        'root-0-actions-0-assignees': [assignee.pk],
        'root-0-actions-0-due_date': timezone.localdate().isoformat(),
        **decision_post(defects),
    }


def admin_post(assignees, *, enabled=True, revision=None):
    if revision is None:
        revision = ActWorkflowRouting.objects.get(pk=1).revision
    return {
        'revision': revision,
        **({'enabled': 'on'} if enabled else {}),
        **{scope: [user.userprofile.pk for user in users] for scope, users in assignees.items()},
    }


class NamedRoutingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_references', stdout=StringIO())
        cls.department = Department.objects.create(code='ACT_NAMED_TEST', name='Учебный отдел')
        cls.admin = employee('route_admin', role=UserProfile.Role.ADMIN, staff=True)
        cls.manager = employee('route_manager', role=UserProfile.Role.MANAGER, staff=True)
        cls.staff = employee('route_staff', staff=True)
        cls.staff.user_permissions.add(*Permission.objects.filter(
            content_type__app_label='acts', content_type__model='actworkflowrouting',
        ))
        cls.author = employee('route_old_otk', role=UserProfile.Role.OTK)
        cls.old_ko = employee('route_old_ko', role=UserProfile.Role.KO)
        cls.old_to = employee('route_old_to', role=UserProfile.Role.TO)
        cls.other_to = employee('route_restricted_to', role=UserProfile.Role.TO_TR)
        cls.action_owner = employee('route_action_owner', department=cls.department)
        cls.roster = {
            scope: [employee(f'route_{scope.lower()}')] for scope in routing.Scope.values
        }

    @property
    def admin_url(self):
        return reverse('admin:acts_actworkflowrouting_change', args=[1])

    def configure(self, *, enabled=True, updates=None, status=302, revision=None):
        roster = {**self.roster, **(updates or {})}
        self.client.force_login(self.admin)
        response = self.client.post(self.admin_url, admin_post(roster, enabled=enabled, revision=revision))
        self.assertEqual(response.status_code, status, response.content[:500])
        return response

    def post_as(self, user, action, act, data=None, status=302):
        self.client.force_login(user)
        response = self.client.post(reverse(f'acts:{action}', args=[act.pk]), data or {})
        self.assertEqual(response.status_code, status, response.content[:350])
        act.refresh_from_db()
        return response

    def check_queue(self, act, *users):
        task = act.tasks.get(source_type=Task.SourceType.ACT_WORKFLOW, status__code='IN_PROGRESS')
        self.assertEqual(set(task.assignees.values_list('user_id', flat=True)), {u.pk for u in users})
        for user in users:
            self.assertTrue(get_visible_acts_queryset(user).filter(pk=act.pk).exists())
        return task

    def test_admin_only_explicit_enable_and_audit(self):
        for forbidden in (self.staff, self.manager, self.roster[routing.Scope.KO_MP][0]):
            self.client.force_login(forbidden)
            self.assertIn(self.client.get(self.admin_url).status_code, (302, 403))
            self.assertIn(self.client.post(self.admin_url, admin_post(self.roster)).status_code, (302, 403))
        self.assertFalse(ActWorkflowRouting.objects.get().enabled)
        self.assertFalse(ActWorkflowResponsibility.objects.exists())

        self.configure(enabled=False, updates={routing.Scope.TO_MIXED: []})
        before = make_act(self.author, workshops.MP_SHOP)
        self.post_as(self.author, 'send_to_ko', before)
        self.check_queue(before, self.old_ko)
        res = self.configure(updates={routing.Scope.TO_MIXED: []}, status=400)
        self.assertContains(res, 'Назначьте ответственных во всех областях', status_code=400)
        self.check_queue(before, self.old_ko)
        self.assertFalse(ActWorkflowRouting.objects.get().enabled)

        self.configure()
        self.assertTrue(ActWorkflowRouting.objects.get().enabled)
        self.check_queue(before, *self.roster[routing.Scope.KO_MP])
        self.assertEqual(LogEntry.objects.filter(object_repr='Ответственные за проработку актов').count(), 2)
        self.assertContains(self.client.get(self.admin_url), 'Ответственные за проработку актов')
        self.configure(revision=0, status=400)

    def test_admin_saves_multiple_people_for_one_scope_and_preserves_the_open_task(self):
        scope = routing.Scope.KO_MP
        first = self.roster[scope][0]
        second = employee('route_second_ko_mp')
        third = employee('route_third_ko_mp')
        fourth = employee('route_fourth_ko_mp')
        self.configure()
        act = make_act(self.author, workshops.MP_SHOP)
        self.post_as(self.author, 'send_to_ko', act)
        task_id = self.check_queue(act, first).pk

        for team in ([first, second], [first, second, third], [first, second, third, fourth]):
            self.configure(updates={scope: team})
            response = self.client.get(self.admin_url)
            self.assertContains(response, f'Выбрано {len(team)}')
            self.assertEqual(
                set(response.context['form'][scope].value()),
                {user.userprofile.pk for user in team},
            )
            self.assertEqual(self.check_queue(act, *team).pk, task_id)
            current_act = Act.objects.get(pk=act.pk)
            for user in team:
                self.assertTrue(can_apply_ko_decision(current_act, user))

        neighbour = employee('route_new_ko_pir')
        kept = [first, third, fourth]
        self.configure(updates={scope: kept})
        self.configure(updates={scope: kept, routing.Scope.KO_PIR: [neighbour]})
        self.assertEqual(self.check_queue(act, *kept).pk, task_id)
        self.assertEqual(
            set(self.client.get(self.admin_url).context['form'][scope].value()),
            {user.userprofile.pk for user in kept},
        )
        self.configure(updates={scope: [], routing.Scope.KO_PIR: [neighbour]}, status=400)
        self.assertEqual(self.check_queue(act, *kept).pk, task_id)
        self.post_as(second, 'ko_decision', act, decision_post(list(act.defects.all())), status=404)
        self.post_as(fourth, 'ko_decision', act, decision_post(list(act.defects.all())))
        self.assertEqual(act.status.code, 'TO_ANALYSIS')

    def test_mp_http_transitions_rework_approval_and_independent_work(self):
        self.configure()
        ko = self.roster[routing.Scope.KO_MP][0]
        to = self.roster[routing.Scope.TO_MP][0]
        rework = self.roster[routing.Scope.OTK_REWORK][0]
        review = self.roster[routing.Scope.OTK_REVIEW][0]
        act = make_act(self.author, workshops.MP_SHOP)
        self.client.force_login(ko)
        self.assertFalse(can_create_act(ko))
        self.assertEqual(self.client.get(reverse('acts:create')).status_code, 302)
        self.post_as(self.author, 'send_to_ko', act)
        self.check_queue(act, ko)
        self.post_as(ko, 'return_to_otk', act, {'comment': 'Уточнить сведения'})
        self.assertEqual(act.status.code, 'CREATED_OTK')
        self.check_queue(act, rework)
        self.client.force_login(rework)
        self.assertEqual(self.client.get(reverse('acts:edit', args=[act.pk])).status_code, 200)
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(reverse('acts:edit', args=[act.pk])).status_code, 404)
        self.post_as(self.author, 'send_to_ko', act, status=404)
        self.post_as(rework, 'send_to_ko', act)
        self.check_queue(act, ko)
        self.assertEqual(list(Notification.objects.filter(
            related_act=act, event_type=Notification.EventType.ACT_RETURNED_TO_OTK,
        ).values_list('recipient_id', flat=True)), [rework.pk])
        for old in (self.old_ko, self.admin, self.manager):
            self.post_as(old, 'ko_decision', act, decision_post(list(act.defects.all())), status=404)
        with self.assertRaises(ActWorkflowError):
            apply_ko_decision(act, self.old_ko, [(act.defects.get(), DECISION, '', {})])
        self.post_as(ko, 'ko_decision', act, decision_post(list(act.defects.all())))
        self.assertEqual(act.status.code, 'TO_ANALYSIS')
        self.check_queue(act, to)
        self.post_as(self.old_to, 'to_analysis', act, analysis_post(self.action_owner), status=404)
        self.post_as(to, 'to_analysis', act, analysis_post(self.action_owner))
        self.check_queue(act, review)
        self.post_as(self.author, 'approve', act, status=404)
        self.post_as(review, 'return_to_to', act, {'comment': 'Уточнить анализ'})
        self.check_queue(act, to)
        self.post_as(to, 'to_analysis', act, analysis_post(self.action_owner))
        self.post_as(review, 'approve', act)
        self.assertEqual(act.status.code, 'ARCHIVED')
        self.assertFalse(act.tasks.filter(source_type=Task.SourceType.ACT_WORKFLOW, status__code='IN_PROGRESS').exists())
        self.assertEqual(
            set(act.tasks.get(source_type=Task.SourceType.ACT).assignees.values_list('user_id', flat=True)),
            {self.action_owner.pk},
        )

    def test_mixed_partial_workshop_decisions_and_reassignment(self):
        ko_mp = self.other_to  # Has a ТО role for a different workshop.
        ko_pir = self.roster[routing.Scope.KO_PIR][0]
        to_mixed = self.roster[routing.Scope.TO_MIXED][0]
        act = make_act(self.author, workshops.MP_SHOP, workshops.PIR_SHOP)
        self.configure(updates={routing.Scope.KO_MP: [ko_mp]})
        self.post_as(self.author, 'send_to_ko', act)
        self.check_queue(act, ko_mp, ko_pir)
        self.assertTrue(can_view_act(act, ko_mp))
        self.assertTrue(get_all_visible_acts_queryset(ko_mp).filter(pk=act.pk).exists())
        mp, pir = list(act.defects.order_by('pk'))
        self.post_as(ko_mp, 'ko_decision', act, decision_post([mp, pir]), status=200)
        self.assertTrue(all(not defect.ko_decision for defect in act.defects.all()))
        response = self.post_as(ko_mp, 'ko_decision', act, decision_post([mp]))
        self.assertEqual(response.url, reverse('acts:list'))
        self.assertEqual(act.status.code, 'KO_REVIEW')
        open_task = self.check_queue(act, ko_pir)
        self.assertFalse(can_apply_ko_decision(act, ko_mp))
        self.assertEqual([user.pk for user in get_comment_participants(act)], [ko_pir.pk])
        self.post_as(ko_pir, 'add_comment', act, {'text': 'Проверка получателей'})
        self.assertFalse(Notification.objects.filter(
            related_act=act, event_type=Notification.EventType.COMMENT_ADDED,
            recipient__in=(ko_mp, self.old_ko),
        ).exists())

        replacement = employee('route_replacement')
        substitute = employee('route_substitute')
        RoleSubstitution.objects.create(
            user=substitute, role=UserProfile.Role.KO_PIR, created_by=self.admin,
            date_from=timezone.localdate(), date_to=timezone.localdate() + timedelta(days=1),
            reason='Учебное замещение',
        )
        self.assertEqual(add_substitute_to_open_act_workflow_tasks(
            substitute, UserProfile.Role.KO_PIR, actor=self.admin,
        ), 0)
        self.post_as(substitute, 'ko_decision', act, decision_post([pir]), status=404)
        self.configure(updates={routing.Scope.KO_MP: [ko_mp], routing.Scope.KO_PIR: [replacement]})
        self.assertEqual(self.check_queue(act, replacement).pk, open_task.pk)
        self.post_as(ko_pir, 'ko_decision', act, decision_post([pir]), status=404)
        assignment_notifications = Notification.objects.filter(
            related_act=act, recipient=replacement, deduplication_key__icontains='act-stage-assignment',
        )
        self.assertEqual(assignment_notifications.count(), 1)
        self.configure(updates={routing.Scope.KO_MP: [ko_mp], routing.Scope.KO_PIR: [replacement]})
        self.assertEqual(assignment_notifications.count(), 1)
        self.post_as(replacement, 'ko_decision', act, decision_post([pir]))
        self.check_queue(act, to_mixed)
        self.post_as(self.roster[routing.Scope.TO_MP][0], 'to_analysis', act, analysis_post(self.action_owner), status=404)
        self.post_as(to_mixed, 'return_to_ko', act, {'comment': 'Проверьте оба дефекта ещё раз'})
        self.check_queue(act, ko_mp, replacement)
        self.assertFalse(act.defects.filter(ko_round=act.ko_round).exists())
        self.assertTrue(act.tasks.filter(pk=open_task.pk, status__code='COMPLETED').exists())

    def test_homogeneous_pir_has_its_own_analysis_owner(self):
        self.configure()
        act = make_act(self.author, workshops.PIR_SHOP)
        self.post_as(self.author, 'send_to_ko', act)
        ko_pir = self.roster[routing.Scope.KO_PIR][0]
        self.check_queue(act, ko_pir)
        self.post_as(ko_pir, 'ko_decision', act, decision_post(list(act.defects.all())))
        analyst = self.roster[routing.Scope.TO_PIR][0]
        self.check_queue(act, analyst)
        self.post_as(self.roster[routing.Scope.TO_MIXED][0], 'to_analysis', act, analysis_post(self.action_owner), status=404)
        self.post_as(analyst, 'to_analysis', act, analysis_post(self.action_owner))
        self.assertEqual(act.status.code, 'OTK_REVIEW')

    def test_lab_and_tr_have_independent_lists_without_new_role_grants(self):
        self.configure()
        response = self.client.get(self.admin_url)
        for label in ('Решение · Лаборатория', 'Анализ · Лаборатория', 'Решение · ТР', 'Анализ · ТР', 'Журнал · Лаборатория'):
            self.assertContains(response, label)
        self.configure(updates={routing.Scope.JOURNAL_LAB: [self.other_to]}, status=400)
        tr_master = employee('tr_master', role=UserProfile.Role.MAS_TR)
        employee('mp_master', role=UserProfile.Role.MAS_MP_RL)
        for code, decision, analysis in (
            (workshops.LAB_SHOP, routing.Scope.KO_LAB, routing.Scope.TO_LAB),
            (workshops.TR_SHOP, routing.Scope.KO_TR, routing.Scope.TO_TR),
        ):
            with self.subTest(workshop=code):
                act = make_act(self.author, code, number=code)
                act.defects.update(defect_type=DefectType.objects.get(code='OTHER'))
                self.post_as(self.author, 'send_to_ko', act)
                decider, analyst = self.roster[decision][0], self.roster[analysis][0]
                self.check_queue(act, decider)
                data = decision_post(list(act.defects.all()))
                for outsider in (analyst, self.old_ko, self.roster[routing.Scope.KO_LEGACY][0],
                                 self.roster[routing.Scope.JOURNAL_LAB][0]):
                    self.post_as(outsider, 'ko_decision', act, data, status=404)
                self.post_as(decider, 'ko_decision', act, data)
                self.check_queue(act, analyst)
                journals = act.tasks.filter(source_type=Task.SourceType.ACT_JOURNAL)
                if code == workshops.TR_SHOP:
                    self.assertEqual(journals.get().assignees.get().user_id, tr_master.pk)
                else:
                    journal = journals.get()
                    keeper = self.roster[routing.Scope.JOURNAL_LAB][0]
                    self.assertEqual(journal.assignees.get().user_id, keeper.pk)
                    self.client.force_login(keeper)
                    self.assertEqual(self.client.get(reverse('tasks:detail', args=[journal.pk])).status_code, 200)
                    self.assertEqual(self.client.get(reverse('acts:detail', args=[act.pk])).status_code, 200)
                    self.assertFalse(get_visible_acts_queryset(keeper).filter(pk=act.pk).exists())
                    self.post_as(keeper, 'to_analysis', act, analysis_post(self.action_owner), status=404)
                self.post_as(self.roster[routing.Scope.TO_MIXED][0], 'to_analysis', act,
                             analysis_post(self.action_owner), status=404)
                self.post_as(analyst, 'to_analysis', act, analysis_post(self.action_owner))
                self.assertEqual(act.status.code, 'OTK_REVIEW')

    def test_empty_lab_journal_does_not_assign_other_masters(self):
        employee('unrelated_master', role=UserProfile.Role.MAS_TR)
        self.configure(updates={routing.Scope.JOURNAL_LAB: []})
        act = make_act(self.author, workshops.LAB_SHOP)
        self.post_as(self.author, 'send_to_ko', act)
        self.post_as(self.roster[routing.Scope.KO_LAB][0], 'ko_decision', act,
                     decision_post(list(act.defects.all())))
        self.check_queue(act, self.roster[routing.Scope.TO_LAB][0])
        self.assertFalse(act.tasks.filter(source_type=Task.SourceType.ACT_JOURNAL).exists())

    def test_unconfigured_workshops_leave_drafts_and_existing_routes_intact(self):
        lab = make_act(self.author, workshops.LAB_SHOP)
        with self.assertRaisesMessage(ActWorkflowError, 'Лаборатория'):
            send_to_ko(lab, self.author)
        omitted = {scope: [] for pair in routing.OPTIONAL_ROUTES.values() for scope in pair}
        self.configure(updates=omitted)
        self.configure(updates={**omitted, routing.Scope.KO_LAB: [self.staff]}, status=400)
        for act in (lab, make_act(self.author, workshops.TR_SHOP, number='ТР-01')):
            with self.assertRaisesMessage(ActWorkflowError, 'не настроен маршрут'):
                send_to_ko(act, self.author)
            act.refresh_from_db()
            self.assertEqual(act.status.code, 'CREATED_OTK')
            self.assertFalse(act.tasks.exists())
        mp = make_act(self.author, workshops.MP_SHOP, number='МП-01')
        self.post_as(self.author, 'send_to_ko', mp)
        self.check_queue(mp, self.roster[routing.Scope.KO_MP][0])
        self.configure()
        self.configure(updates=omitted, status=400)

    def test_enable_requires_tr_route_even_if_open_tr_act_is_already_in_review(self):
        act = make_act(self.author, workshops.TR_SHOP, status='OTK_REVIEW')
        response = self.configure(updates={routing.Scope.KO_TR: [], routing.Scope.TO_TR: []}, status=400)
        self.assertContains(response, act.number, status_code=400)
        self.assertFalse(ActWorkflowRouting.objects.get().enabled)

    def test_rl_decision_and_analysis_have_independent_named_owners(self):
        decider = self.roster[routing.Scope.KO_RL][0]
        legacy = self.roster[routing.Scope.KO_LEGACY][0]
        analyst = self.roster[routing.Scope.TO_RL][0]
        second = employee('route_rl_partner')
        act = make_act(self.author, workshops.RL_SHOP, workshops.RL_SHOP)
        self.configure(updates={routing.Scope.KO_RL: [decider, second]})
        self.post_as(self.author, 'send_to_ko', act)
        self.assertEqual(act.status.code, 'KO_REVIEW')
        self.check_queue(act, decider, second)
        for outsider in (legacy, analyst):
            self.assertFalse(get_visible_acts_queryset(outsider).filter(pk=act.pk).exists())
            self.post_as(outsider, 'ko_decision', act, decision_post(list(act.defects.all())), status=404)
        self.post_as(second, 'ko_decision', act, decision_post(list(act.defects.all())))
        self.assertEqual(act.status.code, 'TO_ANALYSIS')
        self.check_queue(act, analyst)
        self.post_as(analyst, 'to_analysis', act, analysis_post(self.action_owner))
        self.assertEqual(act.status.code, 'OTK_REVIEW')
        self.assertEqual(act.to_analysis_by, analyst)
        self.assertEqual(set(act.defects.values_list('ko_decision_by_id', flat=True)), {second.pk})

    def test_activation_rolls_back_if_an_open_act_cannot_be_routed(self):
        inconsistent = make_act(self.author, workshops.RL_SHOP, status='KO_REVIEW')
        inconsistent.ko_round = 1
        inconsistent.save(update_fields=['ko_round'])
        inconsistent.defects.update(ko_round=1, ko_decision=Act.KoDecision.PROHIBIT_USE)
        res = self.configure(status=400)
        self.assertContains(res, inconsistent.number, status_code=400)
        self.assertFalse(ActWorkflowRouting.objects.get().enabled)
        self.assertFalse(ActWorkflowResponsibility.objects.exists())
        self.assertFalse(inconsistent.tasks.exists())

    def test_reject_inactive_and_prevent_removing_last_scope_from_open_act(self):
        act = make_act(self.author, workshops.MP_SHOP)
        self.configure()
        self.post_as(self.author, 'send_to_ko', act)
        owner = self.roster[routing.Scope.KO_MP][0]
        inactive = employee('route_inactive')
        inactive.is_active = False
        inactive.save(update_fields=['is_active'])
        self.configure(updates={routing.Scope.KO_MP: [inactive]}, status=400)
        self.configure(updates={routing.Scope.KO_MP: []}, status=400)
        self.check_queue(act, owner)

        # The native user form and the profile form cannot deactivate the roster.
        superuser = User.objects.create_superuser('route_superuser', 'route@example.test', 'local-test-password')
        self.client.force_login(superuser)
        for url, data in (
            (reverse('admin:auth_user_change', args=[owner.pk]), {
                'username': owner.username, 'date_joined_0': timezone.localdate().isoformat(),
                'date_joined_1': '10:00:00', 'password': owner.password,
            }),
            (reverse('admin:accounts_userprofile_change', args=[owner.userprofile.pk]), {
                'user': owner.pk, 'role': '',
            }),
        ):
            response = self.client.post(url, data)
            self.assertContains(response, 'Сначала измените назначения в настройке проработки.')
        owner.refresh_from_db()
        self.assertTrue(owner.is_active)
        self.assertTrue(owner.userprofile.is_active)
        self.check_queue(act, owner)


@skipUnlessDBFeature('has_select_for_update')
class NamedRoutingConcurrencyTests(TransactionTestCase):
    def test_reassigned_owner_cannot_submit_from_stale_page(self):
        call_command('seed_references', stdout=StringIO())
        admin = employee('race_admin', role=UserProfile.Role.ADMIN, staff=True)
        author = employee('race_author', role=UserProfile.Role.OTK)
        old_owner = employee('race_old_owner')
        new_owner = employee('race_new_owner')
        initial = {scope: [old_owner.userprofile.pk] for scope in routing.Scope.values}
        settings, _ = save_act_routing(actor=admin, enabled=True, revision=0, selected=initial)
        act = make_act(author, workshops.MP_SHOP)
        act = send_to_ko(act, author)
        defect = act.defects.get()
        changed = Event()
        attempted = Event()
        release = Event()

        def reassign():
            try:
                with transaction.atomic():
                    save_act_routing(
                        actor=admin, enabled=True, revision=settings.revision,
                        selected={**initial, routing.Scope.KO_MP: [new_owner.userprofile.pk]},
                    )
                    changed.set()
                    if not release.wait(10):
                        raise TimeoutError('The verification request did not start.')
            finally:
                connections.close_all()

        def submit():
            try:
                attempted.set()
                apply_ko_decision(act, old_owner, [(defect, DECISION, '', {})])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            update = pool.submit(reassign)
            try:
                self.assertTrue(changed.wait(10))
                old_submission = pool.submit(submit)
                self.assertTrue(attempted.wait(10))
                self.assertFalse(old_submission.done())
            finally:
                release.set()
            update.result(timeout=10)
            with self.assertRaises(ActWorkflowError):
                old_submission.result(timeout=10)
        act.refresh_from_db()
        self.assertEqual(act.status.code, 'KO_REVIEW')
        self.assertEqual(list(act.tasks.get(
            source_type=Task.SourceType.ACT_WORKFLOW, status__code='IN_PROGRESS',
        ).assignees.values_list('user_id', flat=True)), [new_owner.pk])
