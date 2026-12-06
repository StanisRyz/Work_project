import io
import zipfile

from django.contrib.admin.helpers import ACTION_CHECKBOX_NAME
from django.contrib.admin.models import DELETION, LogEntry
from django.contrib.auth.models import Permission, User
from django.db import transaction
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import UserProfile
from realtime.testing import capture_realtime_events

from .models import WindingEntry
from .tests import ENTRY, make_user


class WorkupAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.pdo = make_user('staff_pdo')
        cls.admin = make_user('staff_admin', UserProfile.Role.ADMIN)
        cls.reader = make_user('staff_otk', UserProfile.Role.OTK)
        cls.no_model_permissions = make_user('staff_no_permissions')
        cls.root = User.objects.create_superuser('staff_superuser')
        for user in (cls.pdo, cls.admin, cls.reader, cls.no_model_permissions):
            user.is_staff = True
            user.save(update_fields=['is_staff'])
        permissions = Permission.objects.filter(
            content_type__app_label='calculator', content_type__model='windingentry',
        )
        for user in (cls.pdo, cls.admin, cls.reader):
            user.user_permissions.set(permissions)

    def setUp(self):
        self.client.force_login(self.pdo)
        self.reader_client = Client()
        self.reader_client.force_login(self.reader)
        self.entry_id = self.create_entry()
        self.change_url = reverse('admin:calculator_windingentry_change', args=[self.entry_id])
        self.delete_url = reverse('admin:calculator_windingentry_delete', args=[self.entry_id])
        self.changelist_url = reverse('admin:calculator_windingentry_changelist')

    def create_entry(self, manual=False, **overrides):
        response = self.client.post(
            reverse('calculator:entry_manual_create' if manual else 'calculator:entry_create'),
            {**ENTRY, **overrides}, content_type='application/json',
        )
        self.assertEqual(response.status_code, 201)
        return response.json()['entry']['id']

    def seed_production(self):
        response = self.client.post(
            reverse('calculator:entry_production', args=[self.entry_id]),
            {'batchQuantity': 8, 'actualBatchTimeHours': 6, 'oneCExpression': '3600'},
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 200)

    def production_form(self, **overrides):
        return self.client.post(self.change_url, {
            'batch_quantity': '4', 'actual_batch_time_hours': '6',
            'one_c_expression': '7200', 'production_confirmed': 'on',
            'employee_name': 'Иванов', **overrides,
        })

    def journal(self):
        response = self.reader_client.get(reverse('calculator:entry_list'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response['Cache-Control'])
        return response.json()['entries']

    def revision(self):
        return self.reader_client.get(reverse('realtime:sync')).json()['revisions']['workup']

    def sheet(self):
        response = self.reader_client.get(reverse('calculator:export'))
        with zipfile.ZipFile(io.BytesIO(response.content)) as workbook:
            return workbook.read('xl/worksheets/sheet1.xml').decode('utf-8')

    def bulk_delete(self, entry_ids, **fields):
        return self.client.post(self.changelist_url, {
            'action': 'delete_selected', ACTION_CHECKBOX_NAME: entry_ids, **fields,
        })

    def test_creation_and_recalculation_remain_in_calculator(self):
        add_url = reverse('admin:calculator_windingentry_add')
        calculator_url = reverse('calculator:page')
        snapshot = WindingEntry.objects.get(pk=self.entry_id)
        self.assertContains(self.client.get(self.changelist_url), f'href="{calculator_url}"')
        detail = self.client.get(self.change_url)
        self.assertContains(detail, f'href="{calculator_url}"')
        self.assertEqual(set(detail.context['adminform'].form.fields), {
            'batch_quantity', 'actual_batch_time_hours', 'one_c_expression',
            'employee_name', 'production_confirmed',
        })
        for user in (self.pdo, self.admin, self.root):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get(add_url).status_code, 403)
                self.assertEqual(self.client.post(add_url, {'name': 'forged'}).status_code, 403)
                self.assertEqual(self.production_form(_saveasnew='1').status_code, 403)
        self.assertEqual(self.production_form(
            d='102', name='forged', case_key='forged', calculation_signature='forged',
            source='MANUAL', calculation_version='999', total_time_seconds='999',
            created_by=self.reader.pk,
        ).status_code, 302)
        again = self.client.post(reverse('calculator:entry_create'), ENTRY, content_type='application/json')
        self.assertEqual(again.status_code, 200)
        self.assertFalse(again.json()['created'])
        self.assertEqual(again.json()['entry']['id'], self.entry_id)
        self.assertEqual(again.json()['entry']['d'], 100)
        row = WindingEntry.objects.get()
        for field in ('d', 'name', 'case_key', 'calculation_signature', 'source',
                      'calculation_version', 'total_time_seconds', 'created_by_id'):
            self.assertEqual(getattr(row, field), getattr(snapshot, field), field)

    def test_admin_permissions_remain_required_for_production_and_delete(self):
        for user in (self.pdo, self.admin, self.root):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertTrue(self.client.get(self.change_url).context['has_change_permission'])
                self.assertEqual(self.client.get(self.delete_url).status_code, 200)
        response = self.reader_client.get(self.change_url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['has_change_permission'])
        self.assertIsNone(self.reader_client.get(self.changelist_url).context['action_form'])
        for user in (self.reader, self.no_model_permissions):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                self.assertEqual(self.production_form().status_code, 403)
                self.assertEqual(self.client.post(self.delete_url, {'post': 'yes'}).status_code, 403)
                self.bulk_delete([self.entry_id], post='yes')
        row, = self.journal()
        self.assertFalse(row['productionConfirmed'])

    def test_production_edit_updates_journal_export_and_realtime_after_commit(self):
        self.seed_production()
        before = self.revision()
        with capture_realtime_events() as publisher:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.production_form(
                    one_c_hours='777', actual_unit_time_hours='888', updated_by=self.reader.pk,
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(publisher.events, [])
            self.assertEqual(
                [(event.event_type.value, event.resource_id) for event in publisher.events],
                [('workup.updated', self.entry_id)],
            )
            self.assertIn(self.reader.pk, {target.identifier for target in publisher.published[0][1]})

        entry = WindingEntry.objects.get(pk=self.entry_id)
        self.assertEqual(entry.updated_by, self.pdo)
        row, = self.journal()
        self.assertEqual((row['batchQuantity'], row['actualBatchTimeHours']), (4, 6))
        self.assertEqual((row['actualUnitTimeHours'], row['oneCHours']), (1.5, 2))
        self.assertEqual(row['oneCExpression'], '7200')
        sheet = self.sheet()
        self.assertIn('<c r="L2"><v>1.5</v></c>', sheet)
        self.assertIn('<c r="M2"><v>2.0</v></c>', sheet)
        self.assertNotEqual(before, self.revision())

    def test_bad_values_and_incomplete_confirmation_do_not_write(self):
        self.seed_production()
        before = self.journal()
        with capture_realtime_events() as publisher:
            for field, value in (('one_c_expression', '1/0'), ('batch_quantity', ''),
                                 ('actual_batch_time_hours', '-6')):
                with self.subTest(field=field), self.captureOnCommitCallbacks(execute=True):
                    response = self.production_form(**{field: value})
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(field, response.context['adminform'].form.errors)
            self.assertEqual(publisher.events, [])
        self.assertEqual(before, self.journal())

    def test_draft_with_missing_batch_data_leaves_empty_cells(self):
        self.seed_production()
        response = self.production_form(
            batch_quantity='', production_confirmed='', one_c_expression='',
        )
        self.assertEqual(response.status_code, 302)
        row, = self.journal()
        self.assertFalse(row['productionConfirmed'])
        self.assertEqual(row['actualBatchTimeHours'], 6)
        self.assertIsNone(row['batchQuantity'])
        self.assertIsNone(row['actualUnitTimeHours'])
        self.assertIsNone(row['oneCHours'])
        sheet = self.sheet()
        self.assertIn('<c r="L2"/>', sheet)
        self.assertIn('<c r="M2"/>', sheet)

    def test_resaving_matching_production_data_does_not_invalidate_journal(self):
        self.assertEqual(self.production_form().status_code, 302)
        before = self.revision()
        with capture_realtime_events() as publisher:
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.production_form().status_code, 302)
            self.assertEqual(publisher.events, [])
        self.assertEqual(before, self.revision())

    def test_saving_legacy_production_inputs_corrects_only_their_derived_values(self):
        self.production_form()
        WindingEntry.objects.filter(pk=self.entry_id).update(
            d=102, actual_unit_time_hours=0.75, one_c_hours=1,
        )
        before = WindingEntry.objects.get(pk=self.entry_id)
        self.assertEqual(self.production_form().status_code, 302)
        after = WindingEntry.objects.get(pk=self.entry_id)
        self.assertEqual((after.one_c_hours, after.actual_unit_time_hours), (2, 1.5))
        self.assertEqual((after.d, after.calculation_signature), (102, before.calculation_signature))

    def test_delete_actions_update_reports_and_announce_only_removed_rows(self):
        second = self.create_entry(manual=True)
        third = self.create_entry(manual=True)
        kept = self.create_entry(manual=True)
        with capture_realtime_events() as publisher:
            before = self.revision()
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.client.get(self.delete_url).status_code, 200)
                self.assertEqual(self.client.post(self.delete_url, {'post': 'yes'}).status_code, 302)
                self.assertEqual(publisher.events, [])
            self.assertEqual([row['id'] for row in self.journal()], [second, third, kept])
            self.assertNotEqual(before, self.revision())

            before = self.revision()
            with self.captureOnCommitCallbacks(execute=True):
                response = self.bulk_delete([second, third], index='0')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(self.journal()), 3)
                self.assertEqual(self.bulk_delete([second, third], post='yes').status_code, 302)
                self.assertEqual(len(publisher.events), 1)
            self.assertEqual(
                [(event.event_type.value, event.resource_id) for event in publisher.events],
                [('workup.deleted', pk) for pk in (self.entry_id, second, third)],
            )
        self.assertEqual([row['id'] for row in self.journal()], [kept])
        self.assertEqual(self.sheet().count('<row '), 2)
        self.assertNotEqual(before, self.revision())
        self.assertCountEqual(
            LogEntry.objects.filter(action_flag=DELETION).values_list('object_id', flat=True),
            [str(pk) for pk in (self.entry_id, second, third)],
        )

    def test_rollback_leaves_journal_commit_callbacks_and_admin_log_unchanged(self):
        second = self.create_entry(manual=True)
        before = self.journal()
        with capture_realtime_events() as publisher:
            with self.captureOnCommitCallbacks(execute=True):
                with transaction.atomic():
                    self.assertEqual(self.production_form().status_code, 302)
                    self.assertEqual(self.bulk_delete([second], post='yes').status_code, 302)
                    transaction.set_rollback(True)
            self.assertEqual(publisher.events, [])
        self.assertEqual(before, self.journal())
        self.assertFalse(LogEntry.objects.exists())
