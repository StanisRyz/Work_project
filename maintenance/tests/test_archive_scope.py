import json
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone

from acts.models import ActWorkflowRouting
from calculator.models import WindingEntry
from documents.models import DocumentFolder
from maintenance import database_transfer as dt
from maintenance.preflight import run_source_preflight
from notifications.models import Notification
from protocols.models import ProtocolType
from references.models import DeviationReason

from .test_bundle import BundleFixtureMixin
from .test_media_references import make_media_fixture


def make_winding_entry(user):
    return WindingEntry.objects.create(
        name='Синтетическая запись навивки', case_key='scope-test',
        calculation_signature='scope-test', created_by=user,
        d=10, outer_diameter=30, b=20, tape_thickness_mm=0.1, height_mm=10,
        standard_coefficient=1, raw_complexity_coefficient=1, complexity_coefficient=1,
        winding_time_seconds=3, additional_operations_time_seconds=4, total_time_seconds=7,
    )


@patch.object(connection, 'vendor', 'sqlite')
class ArchiveScopeTests(BundleFixtureMixin, TestCase):
    def setUp(self):
        self.setUpBundleData()
        self.enterContext(override_settings(MEDIA_ROOT=self.media_root))

    def test_fresh_seeds_and_standard_permission_links_export_normally(self):
        permission = Permission.objects.get(content_type__app_label='acts', codename='view_act')
        group = Group.objects.create(name='Синтетическая группа')
        group.permissions.add(permission)
        self.user.groups.add(group)
        self.user.user_permissions.add(permission)
        Session.objects.create(
            session_key='synthetic-session', session_data='sample', expire_date=timezone.now(),
        )
        self.add_attachment()

        bundle = self.bundle_path('supported')
        manifest = dt.export_bundle(bundle)
        self.assertTrue(manifest['complete'])
        self.assertEqual(manifest['bundle_format_version'], 2)
        self.assertEqual(manifest['model_order'], list(dt.TRANSFERABLE_MODELS))
        self.assertEqual(dt.validate_bundle(bundle)['media_count'], 1)
        records = {
            entry['model']: entry['fields']
            for entry in json.loads((bundle / dt.DATA_NAME).read_text(encoding='utf-8'))
        }
        self.assertEqual(records['auth.group']['permissions'], [['view_act', 'acts', 'act']])
        self.assertEqual(records['auth.user']['user_permissions'], [['view_act', 'acts', 'act']])

    def test_both_export_modes_refuse_other_models_files_and_foreign_keys(self):
        winding = make_winding_entry(self.user)
        with self.captureOnCommitCallbacks(execute=True):
            _files, _tombstone = make_media_fixture()
        for flags in ([], ['--allow-missing-media']):
            with self.subTest(flags=flags), self.assertRaises(CommandError) as failed:
                call_command(
                    'export_migration_bundle', '--output', str(self.bundle_path('blocked')),
                    *flags, stdout=StringIO(),
                )
            reason = str(failed.exception)
            for label in (
                'calculator.WindingEntry', 'documents.DocumentVersion', 'boards.BoardCardFile',
                'tasks.TaskAttachment', 'tasks.Task.board_card → boards.BoardCard',
            ):
                self.assertIn(label, reason)
            self.assertNotIn(winding.name, reason)
            self.assertFalse(self.bundle_path('blocked').exists())

    def test_preflight_flags_cannot_override_the_source_scope(self):
        make_winding_entry(self.user)
        with (
            patch('maintenance.preflight.is_default_working_database', return_value=True),
            patch('maintenance.preflight.sqlite_integrity_check', return_value=['ok']),
        ):
            for allow in (False, True):
                with self.subTest(allow=allow):
                    report = run_source_preflight(allow_default_database=allow)
                    scope = next(item for item in report['checks'] if item['name'] == 'source_scope')
                    self.assertFalse(report['ok'])
                    self.assertEqual(scope['status'], 'failed')
                    self.assertIn('calculator.WindingEntry', scope['details'])

    def test_custom_and_changed_seeds_are_refused(self):
        ActWorkflowRouting.objects.filter(pk=1).update(enabled=True)
        DocumentFolder.objects.filter(code='instructions').update(allowed_roles=['OTK'])
        ProtocolType.objects.create(code='CUSTOM_SCOPE', name='Синтетический тип протокола')
        DeviationReason.objects.filter(code='MATERIAL').update(is_active=False)

        with self.assertRaises(dt.TransferError) as failed:
            dt.export_bundle(self.bundle_path('changed-seeds'))

        for label in (
            'acts.ActWorkflowRouting', 'documents.DocumentFolder',
            'protocols.ProtocolType', 'references.DeviationReason',
        ):
            self.assertIn(label, str(failed.exception))
        self.assertNotIn('CUSTOM_SCOPE', str(failed.exception))
        self.assertFalse(self.bundle_path('changed-seeds').exists())

    def test_custom_django_metadata_and_admin_history_are_not_discarded(self):
        act_type = ContentType.objects.get_for_model(self.act)
        ContentType.objects.create(app_label='synthetic_scope', model='other')
        custom = Permission.objects.create(
            content_type=act_type, codename='synthetic_scope', name='Синтетическое разрешение',
        )
        self.user.user_permissions.add(custom)
        LogEntry.objects.create(
            user=self.user, content_type=act_type, object_id=str(self.act.pk),
            object_repr='Синтетическая запись аудита', action_flag=CHANGE,
        )

        with self.assertRaises(dt.TransferError) as failed:
            dt.export_bundle(self.bundle_path('metadata'))

        for label in ('contenttypes.ContentType', 'auth.Permission', 'admin.LogEntry'):
            self.assertIn(label, str(failed.exception))
        self.assertNotIn('Синтетическая запись аудита', str(failed.exception))

    def test_existing_permission_name_changes_are_detected(self):
        Permission.objects.filter(content_type__app_label='acts', codename='view_act').update(
            name='Синтетическое переименование',
        )

        with self.assertRaisesMessage(dt.TransferError, 'auth.Permission'):
            dt.export_bundle(self.bundle_path('changed-permission'))

    def test_absent_old_tables_are_skipped_but_unknown_nonempty_tables_block(self):
        with connection.cursor() as cursor:
            cursor.execute('DROP TABLE calculator_windingentry')
            cursor.execute('CREATE TABLE legacy_extension (payload varchar(40))')
        self.assertEqual(dt.find_source_scope_problems(), [])
        with connection.cursor() as cursor:
            cursor.execute('INSERT INTO legacy_extension (payload) VALUES (%s)', ['synthetic secret text'])

        with self.assertRaises(dt.TransferError) as failed:
            dt.export_bundle(self.bundle_path('unknown-table'))

        self.assertIn('legacy_extension', str(failed.exception))
        self.assertNotIn('synthetic secret text', str(failed.exception))

    @skipUnless(connection.vendor == 'sqlite', 'Проверка служебных таблиц SQLite')
    def test_analysis_statistics_do_not_block_the_export(self):
        with connection.cursor() as cursor:
            cursor.execute('ANALYZE')
            cursor.execute('SELECT 1 FROM sqlite_stat1 LIMIT 1')
            self.assertIsNotNone(cursor.fetchone())

        self.assertTrue(dt.export_bundle(self.bundle_path('analyzed'))['complete'])

    def test_legacy_package_with_an_external_fk_cannot_validate(self):
        Notification.objects.create(
            recipient=self.user, related_act=self.act, event_type=Notification.EventType.COMMENT_ADDED,
            title='Синтетическое уведомление', message='Синтетическое уведомление',
        )
        bundle = self.bundle_path('before-scope-check')
        manifest = dt.export_bundle(bundle)
        data_file = bundle / dt.DATA_NAME
        records = json.loads(data_file.read_text(encoding='utf-8'))
        notification = next(row for row in records if row['model'] == 'notifications.notification')
        notification['fields']['related_protocol'] = 9999
        data_text = dt.canonical_model_payload(records)
        data_file.write_text(data_text, encoding='utf-8')
        manifest['models']['notifications.Notification']['hash'] = dt.text_sha256(
            dt.canonical_model_payload([notification]),
        )
        manifest['data_file'].update(sha256=dt.text_sha256(data_text), size=data_file.stat().st_size)
        (bundle / dt.MANIFEST_NAME).write_text(json.dumps(manifest), encoding='utf-8')

        with self.assertRaisesMessage(dt.TransferError, 'Notification.related_protocol → protocols.Protocol'):
            dt.validate_bundle(bundle)

    def test_verification_finds_out_of_scope_data_on_the_sqlite_source(self):
        bundle = self.bundle_path('preexisting')
        dt.export_bundle(bundle)
        make_winding_entry(self.user)

        report = dt.verify_against_bundle(bundle, allow_missing_media=True)

        self.assertFalse(report['ok'])
        self.assertIn(dt.VERIFY_SCOPE_NOTICE, report['warnings'])
        self.assertTrue(all(entry['matches'] for entry in report['models'].values()))
        self.assertTrue(any('calculator.WindingEntry' in reason for reason in report['differences']))
