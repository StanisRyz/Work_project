from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.mail import BadHeaderError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Department, UserProfile
from acts.models import Act, ActCorrectiveAction, ActCorrectiveActionAssignee, ActDefect, ActHistoryEvent, ActRootAnalysis
from acts.services import (
    add_act_comment,
    add_act_history_event,
    apply_ko_decision,
    apply_structured_to_analysis,
    apply_to_analysis,
    approve_act,
    return_to_ko,
    return_to_otk,
    return_to_to,
    send_to_ko,
)
from notifications.email_delivery import process_delivery
from notifications.models import Notification, NotificationDelivery
from notifications.services import (
    create_notifications,
    notify_action_assigned,
    notify_history_event,
    notify_protocol_approval_required,
    notify_protocol_returned,
    notify_protocol_task_assigned,
)
from protocols.models import (
    QUALITY_PROTOCOL_TYPE_CODE,
    Protocol,
    ProtocolAction,
    ProtocolActionAssignee,
    ProtocolAgendaItem,
    ProtocolApproval,
    ProtocolType,
)
from protocols.services import (
    add_participant,
    add_speech,
    approve_protocol,
    create_protocol,
    return_protocol_for_revision,
    send_protocol_for_approval,
)
from references.models import ActStatus, DefectType, Operation, TaskStatus
from tasks.models import Task
from tasks.services import ensure_act_rejection_task


class NotificationTestMixin:
    @classmethod
    def setUpTestData(cls):
        cls.statuses = {}
        for code, name in (
            ('CREATED_OTK', 'Создан ОТК'),
            ('KO_REVIEW', 'На рассмотрении КО'),
            ('TO_ANALYSIS', 'На анализе ТО'),
            ('OTK_REVIEW', 'На проверке ОТК'),
            ('ARCHIVED', 'Архивирован'),
        ):
            cls.statuses[code], _ = ActStatus.objects.get_or_create(code=code, defaults={'name': name})
        cls.task_status, _ = TaskStatus.objects.get_or_create(
            code='IN_PROGRESS',
            defaults={'name': 'В работе'},
        )
        cls.operation = Operation.objects.create(code='NOTIFY_OP', name='Операция уведомлений')
        cls.defect_type = DefectType.objects.create(code='NOTIFY_DEFECT', name='Дефект уведомлений')
        cls.department = Department.objects.create(code='NOTIFY_TO', name='Технологический отдел')
        cls.otk = cls.create_user('notify_otk', UserProfile.Role.OTK, email='otk@example.test')
        cls.ko = cls.create_user('notify_ko', UserProfile.Role.KO, email='ko@example.test')
        cls.ko_second = cls.create_user('notify_ko_second', UserProfile.Role.KO, email='ko2@example.test')
        cls.to = cls.create_user('notify_to', UserProfile.Role.TO, email='to@example.test')
        cls.to_second = cls.create_user('notify_to_second', UserProfile.Role.TO, email='to2@example.test')
        for user in (cls.to, cls.to_second):
            user.userprofile.department = cls.department
            user.userprofile.save(update_fields=['department'])

    @classmethod
    def create_user(cls, username, role, email=''):
        user = User.objects.create_user(username=username, password='test-password', email=email)
        user.userprofile.role = role
        user.userprofile.save(update_fields=['role'])
        return user

    def create_act(self, status_code='CREATED_OTK', **overrides):
        values = {
            'created_by': self.otk,
            'nomenclature': 'Изделие',
            'status': self.statuses[status_code],
        }
        values.update(overrides)
        return Act.objects.create(**values)

    def create_action(self, act, assignees=None):
        root = ActRootAnalysis.objects.create(act=act, root_cause='Причина')
        action = ActCorrectiveAction.objects.create(
            root_analysis=root,
            comment='Корректирующее мероприятие',
            department=self.department,
            due_date=timezone.localdate() + timedelta(days=1),
        )
        for user in assignees or [self.to]:
            ActCorrectiveActionAssignee.objects.create(corrective_action=action, user=user)
        return action


class NotificationModelTests(NotificationTestMixin, TestCase):
    def test_read_state_and_constraints(self):
        act = self.create_act()
        notification = Notification.objects.create(
            recipient=self.otk,
            actor=self.ko,
            event_type=Notification.EventType.COMMENT_ADDED,
            title='Новое уведомление',
            message='Сообщение',
            related_act=act,
            deduplication_key='comment:1',
        )

        self.assertTrue(notification.mark_read())
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)
        self.assertFalse(notification.mark_read())

        with self.assertRaises(IntegrityError), transaction.atomic():
            Notification.objects.create(
                recipient=self.otk,
                actor=self.ko,
                event_type=Notification.EventType.COMMENT_ADDED,
                title='Дубликат',
                message='Сообщение',
                related_act=act,
                deduplication_key='comment:1',
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Notification.objects.create(
                recipient=self.ko,
                actor=self.otk,
                event_type=Notification.EventType.COMMENT_ADDED,
                title='Некорректное состояние',
                message='Сообщение',
                related_act=act,
                deduplication_key='bad-state',
                is_read=True,
                read_at=None,
            )


class NotificationRoutingTests(NotificationTestMixin, TestCase):
    def assert_recipients(self, event_type, expected):
        self.assertSetEqual(
            set(Notification.objects.filter(event_type=event_type).values_list('recipient__username', flat=True)),
            set(expected),
        )

    def test_role_queue_transitions_notify_all_active_target_users(self):
        inactive = self.create_user('inactive_ko', UserProfile.Role.KO)
        inactive.is_active = False
        inactive.save(update_fields=['is_active'])
        inactive_profile = self.create_user('inactive_profile_ko', UserProfile.Role.KO)
        inactive_profile.userprofile.is_active = False
        inactive_profile.userprofile.save(update_fields=['is_active'])
        act = self.create_act()

        send_to_ko(act, self.otk)
        self.assert_recipients(Notification.EventType.ACT_SENT_TO_KO, ['notify_ko', 'notify_ko_second'])

        apply_ko_decision(act, self.ko, [(None, Act.KoDecision.ALLOW_NO_REWORK, 'Допустить', {})])
        self.assert_recipients(Notification.EventType.ACT_SENT_TO_TO, ['notify_to', 'notify_to_second'])

        apply_to_analysis(act, self.to, 'Причина', 'Мероприятие')
        self.assert_recipients(Notification.EventType.ACT_SENT_TO_OTK, ['notify_otk'])

    def test_every_return_routes_to_previous_processing_stage_without_comment_duplicate(self):
        # A second ОТК employee, so «the creator» and «all ОТК» differ here.
        self.create_user('notify_otk_second', UserProfile.Role.OTK, email='otk2@example.test')

        returned_otk = self.create_act('KO_REVIEW')
        return_to_otk(returned_otk, self.ko, 'Исправить данные.')
        # The creator still holds the ОТК role, so the rework is theirs alone —
        # the same ownership rule `can_work_on_created_otk_act()` enforces.
        self.assert_recipients(Notification.EventType.ACT_RETURNED_TO_OTK, ['notify_otk'])

        # An author who is no longer an eligible ОТК employee would strand the
        # act, so the rework falls back to ОТК at large.
        former = self.create_user('former_otk', UserProfile.Role.OTK, email='former@example.test')
        orphaned = self.create_act('KO_REVIEW', created_by=former)
        former.is_active = False
        former.save(update_fields=['is_active'])
        return_to_otk(orphaned, self.ko, 'Автор недоступен.')
        self.assertSetEqual(
            set(
                Notification.objects.filter(
                    event_type=Notification.EventType.ACT_RETURNED_TO_OTK,
                    related_act=orphaned,
                ).values_list('recipient__username', flat=True)
            ),
            {'notify_otk', 'notify_otk_second'},
        )

        returned_ko = self.create_act('TO_ANALYSIS')
        return_to_ko(returned_ko, self.to, 'Уточнить решение.')
        self.assert_recipients(Notification.EventType.ACT_RETURNED_TO_KO, ['notify_ko', 'notify_ko_second'])

        returned_to = self.create_act('OTK_REVIEW')
        return_to_to(returned_to, self.otk, 'Уточнить анализ.')
        self.assert_recipients(Notification.EventType.ACT_RETURNED_TO_TO, ['notify_to', 'notify_to_second'])
        self.assertFalse(Notification.objects.filter(event_type=Notification.EventType.COMMENT_ADDED).exists())

    def test_assignment_notifies_only_each_active_assignee_and_deduplicates_users(self):
        act = self.create_act('TO_ANALYSIS')
        analysis_data = [{
            'root_cause': 'Причина',
            'actions': [{
                'comment': 'Мероприятие',
                'department': self.department,
                'assignees': [self.to, self.to_second],
                'due_date': timezone.localdate() + timedelta(days=1),
            }],
        }]

        apply_structured_to_analysis(act, self.to, analysis_data)

        action = ActCorrectiveAction.objects.get(root_analysis__act=act)
        notify_action_assigned(action, self.to, [self.to_second, self.to_second])

        self.assert_recipients(Notification.EventType.ACTION_ASSIGNED, ['notify_to', 'notify_to_second'])

    def test_approval_and_normal_comment_are_in_app_only_and_exclude_actor(self):
        act = self.create_act(
            'OTK_REVIEW',
            ko_decision_by=self.ko,
            to_analysis_by=self.to,
        )
        self.create_action(act, [self.to_second])

        approve_act(act, self.otk)

        self.assert_recipients(
            Notification.EventType.ACT_APPROVED,
            ['notify_ko', 'notify_to', 'notify_to_second'],
        )
        # Informational, but still mailed: one delivery per participant.
        self.assertEqual(
            NotificationDelivery.objects.filter(
                notification__event_type=Notification.EventType.ACT_APPROVED,
            ).count(),
            3,
        )

        comment_act = self.create_act('KO_REVIEW')
        add_act_comment(comment_act, self.ko, 'Обычная заметка.')
        self.assert_recipients(Notification.EventType.COMMENT_ADDED, ['notify_ko_second'])
        self.assertFalse(
            NotificationDelivery.objects.filter(
                notification__event_type=Notification.EventType.COMMENT_ADDED,
            ).exists()
        )

    def test_duplicate_event_call_does_not_duplicate_notifications_or_deliveries(self):
        act = self.create_act('KO_REVIEW')
        event = ActHistoryEvent.objects.create(
            act=act,
            user=self.otk,
            event_type=ActHistoryEvent.EventType.SENT_TO_KO,
            message='Передан в КО.',
        )

        notify_history_event(event)
        notify_history_event(event)

        self.assertEqual(Notification.objects.count(), 2)
        self.assertEqual(NotificationDelivery.objects.count(), 2)

    def test_outer_transaction_rollback_removes_workflow_event_notifications_and_deliveries(self):
        act = self.create_act()

        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                send_to_ko(act, self.otk)
                raise RuntimeError('rollback')

        act.refresh_from_db()
        self.assertEqual(act.status.code, 'CREATED_OTK')
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(NotificationDelivery.objects.exists())


class NotificationViewTests(NotificationTestMixin, TestCase):
    def create_notification(self, recipient, key, is_read=False):
        return Notification.objects.create(
            recipient=recipient,
            actor=self.ko,
            event_type=Notification.EventType.COMMENT_ADDED,
            title=f'Уведомление {key}',
            message='Сообщение',
            related_act=self.create_act(),
            deduplication_key=key,
            is_read=is_read,
            read_at=timezone.now() if is_read else None,
        )

    def test_page_requires_login_and_shows_only_own_notifications_with_bell_counter(self):
        own = self.create_notification(self.otk, 'own')
        other = self.create_notification(self.ko, 'other')
        response = self.client.get(reverse('notifications:list'))
        self.assertEqual(response.status_code, 302)

        self.client.force_login(self.otk)
        response = self.client.get(reverse('notifications:list'))

        self.assertContains(response, own.title)
        self.assertNotContains(response, other.title)
        self.assertContains(response, '1 непрочитанных')
        self.assertContains(response, own.related_url)

    def test_bell_menu_excludes_already_read_notifications_and_shows_empty_placeholder(self):
        read = self.create_notification(self.otk, 'bell-already-read', is_read=True)
        self.client.force_login(self.otk)

        response = self.client.get(reverse('acts:list'))

        self.assertNotIn(read, response.context['recent_notifications'])
        self.assertContains(response, 'Новых уведомлений нет.')
        self.assertContains(response, 'data-notification-empty')

    def test_unread_filter_mark_one_and_mark_all_are_owner_only_posts(self):
        unread = self.create_notification(self.otk, 'unread')
        read = self.create_notification(self.otk, 'read', is_read=True)
        other = self.create_notification(self.ko, 'other')
        self.client.force_login(self.otk)

        response = self.client.get(reverse('notifications:list'), {'filter': 'unread'})
        page_titles = [notification.title for notification in response.context['page_obj']]
        self.assertIn(unread.title, page_titles)
        self.assertNotIn(read.title, page_titles)

        mark_url = reverse('notifications:mark_read', args=[unread.pk])
        self.assertEqual(self.client.get(mark_url).status_code, 405)
        self.assertEqual(self.client.post(reverse('notifications:mark_read', args=[other.pk])).status_code, 404)
        self.client.post(mark_url)
        unread.refresh_from_db()
        self.assertTrue(unread.is_read)
        self.assertIsNotNone(unread.read_at)

        second = self.create_notification(self.otk, 'second')
        self.client.post(reverse('notifications:mark_all_read'))
        second.refresh_from_db()
        other.refresh_from_db()
        self.assertTrue(second.is_read)
        self.assertFalse(other.is_read)

    def test_marking_one_read_returns_to_the_same_page_and_filter(self):
        notification = self.create_notification(self.otk, 'page three')
        self.client.force_login(self.otk)

        response = self.client.post(
            reverse('notifications:mark_read', args=[notification.pk]),
            {'filter': 'unread', 'page': '3'},
        )
        self.assertRedirects(
            response, f"{reverse('notifications:list')}?filter=unread&page=3",
            fetch_redirect_response=False,
        )

        forged = self.client.post(
            reverse('notifications:mark_read', args=[notification.pk]),
            {'filter': 'https://evil.example', 'page': '//evil.example'},
        )
        self.assertRedirects(
            forged, reverse('notifications:list'), fetch_redirect_response=False
        )

    def test_notifications_are_paginated(self):
        for index in range(22):
            self.create_notification(self.otk, f'page-{index}')
        self.client.force_login(self.otk)

        response = self.client.get(reverse('notifications:list'))

        self.assertEqual(len(response.context['page_obj']), 20)
        self.assertEqual(response.context['page_obj'].paginator.num_pages, 2)

    def test_bulk_mark_read_marks_only_shown_notifications_and_returns_unread_count(self):
        shown = self.create_notification(self.otk, 'bell-shown')
        not_shown = self.create_notification(self.otk, 'bell-not-shown')
        self.client.force_login(self.otk)

        response = self.client.post(reverse('notifications:mark_read_bulk'), {'ids': [shown.pk]})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'unread_count': 1})
        shown.refresh_from_db()
        not_shown.refresh_from_db()
        self.assertTrue(shown.is_read)
        self.assertIsNotNone(shown.read_at)
        self.assertFalse(not_shown.is_read)

    def test_bulk_mark_read_ignores_another_users_notifications(self):
        own = self.create_notification(self.otk, 'bell-own')
        other = self.create_notification(self.ko, 'bell-other')
        self.client.force_login(self.otk)

        response = self.client.post(
            reverse('notifications:mark_read_bulk'), {'ids': [own.pk, other.pk]}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'unread_count': 0})
        other.refresh_from_db()
        self.assertFalse(other.is_read)

    def test_bulk_mark_read_ignores_invalid_ids_without_error(self):
        self.client.force_login(self.otk)

        response = self.client.post(
            reverse('notifications:mark_read_bulk'), {'ids': ['not-an-id', '', '9999999']}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'unread_count': 0})

    def test_bulk_mark_read_get_request_does_not_modify_state(self):
        notification = self.create_notification(self.otk, 'bell-get')
        self.client.force_login(self.otk)

        response = self.client.get(reverse('notifications:mark_read_bulk'), {'ids': [notification.pk]})

        self.assertEqual(response.status_code, 405)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_bulk_mark_read_requires_login(self):
        notification = self.create_notification(self.otk, 'bell-anon')

        response = self.client.post(reverse('notifications:mark_read_bulk'), {'ids': [notification.pk]})

        self.assertEqual(response.status_code, 302)
        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_bulk_mark_read_repeat_call_is_idempotent(self):
        notification = self.create_notification(self.otk, 'bell-repeat')
        self.client.force_login(self.otk)
        url = reverse('notifications:mark_read_bulk')

        first = self.client.post(url, {'ids': [notification.pk]})
        second = self.client.post(url, {'ids': [notification.pk]})

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json(), {'unread_count': 0})
        self.assertEqual(second.json(), {'unread_count': 0})
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_bulk_mark_read_with_no_unread_notifications_is_handled_cleanly(self):
        self.client.force_login(self.otk)

        response = self.client.post(reverse('notifications:mark_read_bulk'), {'ids': []})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'unread_count': 0})

    def test_bell_menu_marks_only_recent_unread_notifications_when_opened(self):
        self.client.force_login(self.otk)
        older_unread = self.create_notification(self.otk, 'bell-older')
        recent = [self.create_notification(self.otk, f'bell-recent-{i}') for i in range(5)]

        response = self.client.get(reverse('acts:list'))
        self.assertContains(response, 'data-notification-menu')
        self.assertContains(response, 'data-notification-unread="true"')
        shown_ids = [
            notification.pk
            for notification in response.context['recent_notifications']
        ]
        self.assertNotIn(older_unread.pk, shown_ids)

        bulk_response = self.client.post(reverse('notifications:mark_read_bulk'), {'ids': shown_ids})

        self.assertEqual(bulk_response.status_code, 200)
        self.assertEqual(bulk_response.json(), {'unread_count': 1})
        older_unread.refresh_from_db()
        self.assertFalse(older_unread.is_read)
        for notification in recent:
            notification.refresh_from_db()
            self.assertTrue(notification.is_read)


@override_settings(
    EMAIL_NOTIFICATIONS_ENABLED=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    APP_BASE_URL='https://quality.example.test',
    DEFAULT_FROM_EMAIL='quality@example.test',
    EMAIL_NOTIFICATION_RETRY_DELAY_SECONDS=0,
    EMAIL_NOTIFICATION_MAX_ATTEMPTS=2,
)
class NotificationEmailTests(NotificationTestMixin, TestCase):
    DEFECT_DESCRIPTION = 'Описание дефекта, которое не должно попасть в письмо.'

    def queue_delivery(self, recipient=None):
        act = self.create_act('KO_REVIEW')
        # Defect text lives on the defect now, and must stay out of the email.
        ActDefect.objects.create(
            act=act,
            workshop=ActDefect.Workshop.MP_SHOP,
            defect_type=self.defect_type,
            description=self.DEFECT_DESCRIPTION,
            detected_at=timezone.localdate(),
        )
        notifications = create_notifications(
            event_type=Notification.EventType.ACT_SENT_TO_KO,
            act=act,
            actor=self.otk,
            recipients=[recipient or self.ko],
            source_key=f'test:{act.pk}',
        )
        return notifications[0].deliveries.get(), act

    def test_successful_delivery_uses_safe_text_and_html_templates_and_authenticated_link(self):
        delivery, act = self.queue_delivery()

        result = process_delivery(delivery.pk)

        delivery.refresh_from_db()
        self.assertEqual(result, NotificationDelivery.Status.SENT)
        self.assertEqual(delivery.status, NotificationDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 1)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn(act.number, message.subject)
        self.assertIn(f'https://quality.example.test/quality/acts/{act.pk}/', message.body)
        self.assertIn('Требуемое действие', message.body)
        self.assertNotIn(self.DEFECT_DESCRIPTION, message.body)
        self.assertEqual(message.alternatives[0].mimetype, 'text/html')

    def test_return_comment_is_not_in_email_content(self):
        act = self.create_act('KO_REVIEW')
        confidential_comment = 'Секретная причина возврата.'
        return_to_otk(act, self.ko, confidential_comment)
        delivery = NotificationDelivery.objects.get(
            notification__event_type=Notification.EventType.ACT_RETURNED_TO_OTK,
        )

        process_delivery(delivery.pk)

        message = mail.outbox[0]
        self.assertNotIn(confidential_comment, message.body)
        self.assertNotIn(confidential_comment, message.alternatives[0].content)

    @override_settings(EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_disabled_email_is_skipped_at_creation_without_old_backlog(self):
        act = self.create_act()
        notification = create_notifications(
            event_type=Notification.EventType.ACT_SENT_TO_KO,
            act=act,
            actor=self.otk,
            recipients=[self.ko],
            source_key='disabled',
        )[0]

        delivery = notification.deliveries.get()
        self.assertEqual(delivery.status, NotificationDelivery.Status.SKIPPED)
        self.assertIn('отключены', delivery.last_error)

    def test_missing_email_is_skipped(self):
        user = self.create_user('no_email', UserProfile.Role.KO)
        delivery, _act = self.queue_delivery(user)
        self.assertEqual(delivery.status, NotificationDelivery.Status.SKIPPED)
        self.assertIn('не указан', delivery.last_error)

    def test_retryable_and_permanent_failures_and_attempt_limit(self):
        retryable, _act = self.queue_delivery()
        with mock.patch('notifications.email_delivery._send_email', side_effect=OSError('temporary')):
            self.assertEqual(process_delivery(retryable.pk), NotificationDelivery.Status.PENDING)
        retryable.refresh_from_db()
        self.assertEqual(retryable.attempts, 1)

        with mock.patch('notifications.email_delivery._send_email', side_effect=OSError('temporary')):
            self.assertEqual(process_delivery(retryable.pk), NotificationDelivery.Status.FAILED)
        retryable.refresh_from_db()
        self.assertEqual(retryable.attempts, 2)

        permanent, _act = self.queue_delivery(self.ko_second)
        with mock.patch('notifications.email_delivery._send_email', side_effect=BadHeaderError('invalid header')):
            self.assertEqual(process_delivery(permanent.pk), NotificationDelivery.Status.FAILED)
        permanent.refresh_from_db()
        self.assertEqual(permanent.attempts, 1)
        self.assertIn('invalid header', permanent.last_error)

    @override_settings(EMAIL_HOST_PASSWORD='smtp-secret')
    def test_delivery_errors_are_sanitized(self):
        delivery, _act = self.queue_delivery()
        with mock.patch(
            'notifications.email_delivery._send_email',
            side_effect=OSError('smtp-secret\nconnection lost'),
        ):
            process_delivery(delivery.pk)

        delivery.refresh_from_db()
        self.assertNotIn('smtp-secret', delivery.last_error)
        self.assertNotIn('\n', delivery.last_error)
        self.assertIn('[скрыто]', delivery.last_error)

    def test_management_command_processes_batch(self):
        delivery, _act = self.queue_delivery()
        output = StringIO()

        call_command('process_notification_deliveries', batch_size=1, stdout=output)

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationDelivery.Status.SENT)
        self.assertIn('обработано — 1', output.getvalue())
        self.assertIn('отправлено — 1', output.getvalue())

    def test_management_command_empty_queue_exits_successfully(self):
        output = StringIO()

        call_command('process_notification_deliveries', stdout=output)

        self.assertIn('обработано — 0', output.getvalue())
        self.assertIn('ошибок — 0', output.getvalue())

    @override_settings(EMAIL_NOTIFICATIONS_ENABLED=False)
    def test_management_command_skips_existing_pending_delivery_when_email_is_disabled(self):
        delivery, _act = self.queue_delivery()
        delivery.status = NotificationDelivery.Status.PENDING
        delivery.last_error = ''
        delivery.save(update_fields=['status', 'last_error'])

        call_command('process_notification_deliveries', stdout=StringIO())

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationDelivery.Status.SKIPPED)
        self.assertEqual(len(mail.outbox), 0)

    def test_second_run_does_not_resend_successful_delivery(self):
        delivery, _act = self.queue_delivery()

        call_command('process_notification_deliveries', stdout=StringIO())
        call_command('process_notification_deliveries', stdout=StringIO())

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_overlapping_processing_cannot_claim_the_same_delivery_twice(self):
        delivery, _act = self.queue_delivery()
        real_send = mail.get_connection().send_messages
        nested_results = []

        def overlapping_send(notification):
            nested_results.append(process_delivery(delivery.pk))
            message = mail.EmailMessage(to=[notification.recipient.email])
            return real_send([message])

        with mock.patch('notifications.email_delivery._send_email', side_effect=overlapping_send) as send:
            result = process_delivery(delivery.pk)

        delivery.refresh_from_db()
        self.assertEqual(result, NotificationDelivery.Status.SENT)
        self.assertEqual(nested_results, [NotificationDelivery.Status.PROCESSING])
        self.assertEqual(send.call_count, 1)
        self.assertEqual(delivery.attempts, 1)

    def test_smtp_error_does_not_damage_notification_or_related_act(self):
        delivery, act = self.queue_delivery()
        notification_id = delivery.notification_id

        with mock.patch('notifications.email_delivery._send_email', side_effect=OSError('offline')):
            process_delivery(delivery.pk)

        self.assertTrue(Notification.objects.filter(pk=notification_id, related_act=act).exists())
        self.assertTrue(Act.objects.filter(pk=act.pk).exists())
        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationDelivery.Status.PENDING)

    def test_management_command_stops_after_one_batch(self):
        first, _act = self.queue_delivery()
        second, _act = self.queue_delivery(self.ko_second)

        call_command('process_notification_deliveries', batch_size=1, stdout=StringIO())

        first.refresh_from_db()
        second.refresh_from_db()
        statuses = [first.status, second.status]
        self.assertEqual(statuses.count(NotificationDelivery.Status.SENT), 1)
        self.assertEqual(statuses.count(NotificationDelivery.Status.PENDING), 1)

    @override_settings(EMAIL_NOTIFICATION_PROCESSING_TIMEOUT_SECONDS=60)
    def test_management_command_recovers_stale_delivery_and_preserves_attempt_count(self):
        delivery, _act = self.queue_delivery()
        delivery.status = NotificationDelivery.Status.PROCESSING
        delivery.attempts = 1
        delivery.started_at = timezone.now() - timedelta(minutes=2)
        delivery.save(update_fields=['status', 'attempts', 'started_at'])

        call_command('process_notification_deliveries', stdout=StringIO())

        delivery.refresh_from_db()
        self.assertEqual(delivery.status, NotificationDelivery.Status.SENT)
        self.assertEqual(delivery.attempts, 2)


class NotificationSourceTests(NotificationTestMixin, TestCase):
    """Notifications from all three sources, end to end through the workflows.

    Three scenarios rather than a source matrix. What generalizing the source
    can break is: an act notification silently changing meaning, a protocol
    round notifying the wrong people or notifying them twice, and finalization
    either forgetting the author or turning an approval queue task into a
    second «вам назначена задача».
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.quality = ProtocolType.objects.get(code=QUALITY_PROTOCOL_TYPE_CODE)
        for user in (cls.otk, cls.ko, cls.to):
            user.userprofile.department = cls.department
            user.userprofile.position = 'Специалист'
            user.userprofile.save(update_fields=['department', 'position'])

    def _protocol(self, *, approvers=(), assignees=()):
        """A structurally complete protocol, ready to be submitted."""
        protocol = create_protocol(self.quality, self.otk)
        for order, user in enumerate(approvers, start=1):
            add_participant(
                protocol, user, department=self.department,
                requires_approval=True, display_order=order,
            )
        ProtocolAgendaItem.objects.create(protocol=protocol, text='Вопрос', display_order=0)
        add_speech(protocol, protocol.participants.get(user=self.otk), 'Доложил.')
        if assignees:
            action = ProtocolAction.objects.create(
                protocol=protocol, task_text='Проверить оснастку',
                department=self.department,
                due_date=timezone.localdate() + timedelta(days=7),
                display_order=0,
            )
            for user in assignees:
                ProtocolActionAssignee.objects.create(action=action, user=user)
        return protocol

    def _of(self, event_type, recipient=None):
        rows = Notification.objects.filter(event_type=event_type)
        if recipient is not None:
            rows = rows.filter(recipient=recipient)
        return list(rows.order_by('pk'))

    def test_existing_act_notifications_keep_their_source_url_and_delivery(self):
        act = self.create_act('CREATED_OTK')
        send_to_ko(act, self.otk)

        notification = Notification.objects.get(
            recipient=self.ko, event_type=Notification.EventType.ACT_SENT_TO_KO
        )
        # Classified as an act notification, with only the act relation set.
        self.assertEqual(notification.source_type, Notification.SourceType.ACT)
        self.assertEqual(notification.related_act, act)
        self.assertIsNone(notification.related_protocol_id)
        self.assertIsNone(notification.related_task_id)
        # Same text, same act link, same «открыть» caption as before.
        self.assertEqual(notification.title, f'Акт {act.number} передан на решение')
        self.assertEqual(notification.related_url, reverse('acts:detail', args=[act.pk]))
        self.assertEqual(notification.related_label, 'Открыть акт')
        # Email eligibility and read state are untouched by the generalization.
        self.assertEqual(notification.deliveries.count(), 1)
        self.assertTrue(notification.mark_read())
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

        # And the source shape is now enforced by the database itself.
        with self.assertRaises(IntegrityError), transaction.atomic():
            Notification.objects.create(
                recipient=self.to,
                event_type=Notification.EventType.COMMENT_ADDED,
                title='Смешанный источник', message='—',
                source_type=Notification.SourceType.ACT,
                related_act=act, related_protocol=self._protocol(),
                deduplication_key='mixed-source',
            )

    def test_approval_round_and_return_notify_once_per_business_fact(self):
        protocol = self._protocol(approvers=[self.ko, self.to])
        send_protocol_for_approval(protocol, self.otk)
        protocol.refresh_from_db()

        required = self._of(Notification.EventType.PROTOCOL_APPROVAL_REQUIRED)
        self.assertEqual({item.recipient for item in required}, {self.ko, self.to})
        first = required[0]
        self.assertEqual(first.source_type, Notification.SourceType.PROTOCOL)
        self.assertEqual(first.related_protocol, protocol)
        self.assertIsNone(first.related_act_id)
        self.assertEqual(first.title, f'Требуется согласование протокола Качество №{protocol.number}')
        self.assertEqual(first.related_url, reverse('protocols:detail', args=[protocol.pk]))
        self.assertEqual(first.related_label, 'Открыть протокол')
        # An approval queue task is not work: it adds no assignment notification.
        self.assertEqual(self._of(Notification.EventType.PROTOCOL_TASK_ASSIGNED), [])
        # Protocol approval is a required action, so it is mailed too.
        self.assertEqual(
            NotificationDelivery.objects.filter(notification__in=required).count(), 2
        )
        # Repeating the service for the same round changes nothing.
        approval = ProtocolApproval.objects.get(protocol=protocol, user=self.ko)
        self.assertEqual(notify_protocol_approval_required(protocol, approval, self.otk), [])
        self.assertEqual(len(self._of(Notification.EventType.PROTOCOL_APPROVAL_REQUIRED)), 2)

        return_protocol_for_revision(
            protocol, self.ko, 'Уточните сроки.', expected_revision=protocol.revision,
        )
        protocol.refresh_from_db()
        returned = self._of(Notification.EventType.PROTOCOL_RETURNED_FOR_REVISION)
        self.assertEqual([item.recipient for item in returned], [self.otk])
        self.assertEqual(returned[0].source_type, Notification.SourceType.PROTOCOL)
        # The reason stays on the approval row; the notification never repeats it.
        self.assertNotIn('Уточните сроки.', returned[0].message)
        self.assertNotIn('Уточните сроки.', returned[0].title)
        self.assertEqual(notify_protocol_returned(protocol, self.ko), [])

        # A new revision is a new business fact: everyone is asked again.
        send_protocol_for_approval(protocol, self.otk)
        protocol.refresh_from_db()
        self.assertEqual(protocol.revision, 2)
        self.assertEqual(len(self._of(Notification.EventType.PROTOCOL_APPROVAL_REQUIRED)), 4)

    def test_protocol_task_assignment_names_the_author_as_initiator(self):
        """Задачу ставит автор протокола, а не тот, кто согласовал последним.

        Задачи и так создаются от имени автора (`Task.created_by`), но
        уведомление об их назначении называло инициатором последнего
        согласующего — единственное место, где исполнитель вообще видит,
        от кого пришла работа.
        """
        protocol = self._protocol(approvers=[self.ko], assignees=[self.to])
        protocol = send_protocol_for_approval(protocol, self.otk)
        approve_protocol(protocol, self.ko, expected_revision=protocol.revision)
        # Последним согласует `self.to` — и именно он финализирует протокол.
        approve_protocol(protocol, self.to, expected_revision=protocol.revision)
        protocol.refresh_from_db()
        self.assertEqual(protocol.status, Protocol.Status.ARCHIVED)

        task = Task.objects.get(source_type=Task.SourceType.PROTOCOL_ACTION)
        self.assertEqual(task.created_by, self.otk)
        assigned = self._of(Notification.EventType.PROTOCOL_TASK_ASSIGNED)
        self.assertEqual([item.recipient for item in assigned], [self.to])
        self.assertEqual(assigned[0].actor, self.otk)

        # А вот «протокол согласован» остаётся фактом последнего согласующего:
        # это он сообщает автору, что документ подписан.
        approved = self._of(Notification.EventType.PROTOCOL_APPROVED)
        self.assertEqual([item.actor for item in approved], [self.to])

    def test_finalization_notifies_the_author_and_the_real_task_assignees(self):
        protocol = self._protocol(approvers=[self.ko], assignees=[self.to, self.otk])
        protocol = send_protocol_for_approval(protocol, self.otk)
        # Both required approvers: the participant marked for approval, and
        # the assignee a protocol task made an approver automatically.
        approve_protocol(protocol, self.ko, expected_revision=protocol.revision)
        approve_protocol(protocol, self.to, expected_revision=protocol.revision)
        protocol.refresh_from_db()
        self.assertEqual(protocol.status, Protocol.Status.ARCHIVED)

        approved = self._of(Notification.EventType.PROTOCOL_APPROVED)
        self.assertEqual([item.recipient for item in approved], [self.otk])
        self.assertEqual(approved[0].source_type, Notification.SourceType.PROTOCOL)
        self.assertEqual(approved[0].title, f'Протокол Качество №{protocol.number} согласован')

        # The real task notifies both assignees — including the author, who is
        # an executor here even though they never approve their own protocol.
        task = Task.objects.get(source_type=Task.SourceType.PROTOCOL_ACTION)
        assigned = self._of(Notification.EventType.PROTOCOL_TASK_ASSIGNED)
        self.assertEqual({item.recipient for item in assigned}, {self.to, self.otk})
        for item in assigned:
            self.assertEqual(item.source_type, Notification.SourceType.TASK)
            self.assertEqual(item.related_task, task)
            self.assertIsNone(item.related_protocol_id)
            self.assertEqual(item.related_url, reverse('tasks:detail', args=[task.pk]))
            self.assertEqual(item.related_label, 'Открыть задачу')
        # The approval queue task never produces one of these.
        approval_task = ProtocolApproval.objects.get(protocol=protocol, user=self.ko).task
        self.assertFalse(
            Notification.objects.filter(related_task=approval_task).exists()
        )
        with self.assertRaises(ValueError):
            notify_protocol_task_assigned(approval_task, self.otk, [self.ko])

        # Zero required approvers: the submission itself archives the protocol,
        # so actor and recipient are the same author — and it still notifies.
        solo = self._protocol()
        send_protocol_for_approval(solo, self.otk)
        solo.refresh_from_db()
        self.assertEqual(solo.status, Protocol.Status.ARCHIVED)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.otk,
                related_protocol=solo,
                event_type=Notification.EventType.PROTOCOL_APPROVED,
            ).exists()
        )


@override_settings(
    EMAIL_NOTIFICATIONS_ENABLED=True,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    APP_BASE_URL='https://quality.example.test',
    DEFAULT_FROM_EMAIL='quality@example.test',
)
class GenericNotificationEmailTests(NotificationTestMixin, TestCase):
    """One email worker for all three sources.

    The regression this guards is the renderer's old assumption that every
    email notification has a `related_act`: a protocol or task notification
    would raise on `notification.related_act.number` and the delivery would
    fail forever. Each case therefore renders a real notification produced by
    its own workflow and checks the link it points at.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.quality = ProtocolType.objects.get(code=QUALITY_PROTOCOL_TYPE_CODE)
        # Seeded by the department migration in most databases.
        cls.pdo_department, _ = Department.objects.get_or_create(
            code='PDO', defaults={'name': 'ПДО'}
        )
        cls.pdo = cls.create_user('notify_pdo', UserProfile.Role.KO, email='pdo@example.test')
        cls.pdo.userprofile.department = cls.pdo_department
        cls.pdo.userprofile.save(update_fields=['department'])
        for user in (cls.otk, cls.ko, cls.to):
            user.userprofile.department = cls.department
            user.userprofile.position = 'Специалист'
            user.userprofile.save(update_fields=['department', 'position'])

    def send_one(self, **filters):
        """Process the single delivery matching `filters` and return its email."""
        delivery = NotificationDelivery.objects.get(**filters)
        self.assertEqual(process_delivery(delivery.pk), NotificationDelivery.Status.SENT)
        return mail.outbox[-1]

    def test_act_protocol_and_task_notifications_all_render_and_link_to_their_source(self):
        # ACT — unchanged behaviour, still keyed on the act number and link.
        act = self.create_act()
        send_to_ko(act, self.otk)
        message = self.send_one(
            notification__event_type=Notification.EventType.ACT_SENT_TO_KO,
            notification__recipient=self.ko,
        )
        self.assertIn(act.number, message.subject)
        self.assertIn(f'https://quality.example.test/quality/acts/{act.pk}/', message.body)

        # PROTOCOL — no `related_act` at all, and a protocol link.
        protocol = create_protocol(self.quality, self.otk)
        add_participant(
            protocol, self.ko, department=self.department,
            requires_approval=True, display_order=1,
        )
        ProtocolAgendaItem.objects.create(protocol=protocol, text='Вопрос', display_order=0)
        add_speech(protocol, protocol.participants.get(user=self.otk), 'Доложил.')
        action = ProtocolAction.objects.create(
            protocol=protocol, task_text='Проверить оснастку',
            department=self.department,
            due_date=timezone.localdate() + timedelta(days=7),
            display_order=0,
        )
        ProtocolActionAssignee.objects.create(action=action, user=self.to)
        send_protocol_for_approval(protocol, self.otk)
        protocol.refresh_from_db()

        approval_notification = Notification.objects.get(
            event_type=Notification.EventType.PROTOCOL_APPROVAL_REQUIRED,
            recipient=self.ko,
        )
        self.assertIsNone(approval_notification.related_act_id)
        message = self.send_one(notification=approval_notification)
        self.assertIn(f'Протокол Качество №{protocol.number}', message.body)
        self.assertIn(f'https://quality.example.test/quality/protocols/{protocol.pk}/', message.body)
        self.assertIn('Открыть протокол', message.body)

        # TASK — the generated protocol task, named as a task and linked to it.
        approve_protocol(protocol, self.ko, expected_revision=protocol.revision)
        approve_protocol(protocol, self.to, expected_revision=protocol.revision)
        task = Task.objects.get(source_type=Task.SourceType.PROTOCOL_ACTION)
        task_notification = Notification.objects.get(
            event_type=Notification.EventType.PROTOCOL_TASK_ASSIGNED,
            recipient=self.to,
        )
        self.assertIsNone(task_notification.related_act_id)
        message = self.send_one(notification=task_notification)
        self.assertIn(f'Задача №{task.pk}', message.body)
        self.assertIn(f'Протокол Качество №{protocol.number}', message.body)
        self.assertIn(f'https://quality.example.test/quality/tasks/{task.pk}/', message.body)
        self.assertIn(task.due_date.strftime('%d.%m.%Y'), message.body)
        # The stored source code is never what the recipient reads.
        self.assertNotIn('PROTOCOL_ACTION', message.body)

    def test_rejection_task_notifies_every_pdo_recipient_once_and_only_when_created(self):
        second_pdo = self.create_user('notify_pdo_second', UserProfile.Role.TO, email='pdo2@example.test')
        second_pdo.userprofile.department = self.pdo_department
        second_pdo.userprofile.save(update_fields=['department'])
        act = self.create_act('KO_REVIEW', order_number='42', due_date=timezone.localdate())
        defect = ActDefect.objects.create(
            act=act,
            workshop=ActDefect.Workshop.MP_SHOP,
            defect_type=self.defect_type,
            description='Описание дефекта.',
            detected_at=timezone.localdate(),
            nonconforming_quantity=3,
            znp_number='7',
            party_number='9',
        )

        apply_ko_decision(act, self.ko, [(defect, Act.KoDecision.PROHIBIT_USE, 'Запрет.', {})])

        task = Task.objects.get(source_type=Task.SourceType.ACT_REJECTION, act=act)
        assigned = Notification.objects.filter(
            event_type=Notification.EventType.ACT_REJECTION_ASSIGNED,
        )
        self.assertSetEqual(
            set(assigned.values_list('recipient__username', flat=True)),
            {'notify_pdo', 'notify_pdo_second'},
        )
        for notification in assigned:
            self.assertEqual(notification.source_type, Notification.SourceType.TASK)
            self.assertEqual(notification.related_task, task)
            self.assertIsNone(notification.related_act_id)
            self.assertEqual(notification.deliveries.count(), 1)

        # Идемпотентность: the task already exists, so a repeated call creates
        # neither a second task nor a second notification.
        self.assertIsNone(
            ensure_act_rejection_task(act, [defect], created_by=self.ko)
        )
        self.assertEqual(Task.objects.filter(source_type=Task.SourceType.ACT_REJECTION).count(), 1)
        self.assertEqual(assigned.count(), 2)

        message = self.send_one(notification=assigned.order_by('pk').first())
        self.assertIn(f'Задача №{task.pk}', message.body)
        self.assertIn(f'Брак по акту {act.number}', message.body)
        self.assertIn(f'https://quality.example.test/quality/tasks/{task.pk}/', message.body)
        self.assertNotIn('ACT_REJECTION', message.body)
