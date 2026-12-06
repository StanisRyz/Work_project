from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Barrier, current_thread
from time import monotonic, sleep
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone

from accounts.models import UserProfile
from references.models import TaskStatus

from . import services
from .models import TRASH_RETENTION_DAYS, Document, DocumentFolder, DocumentHistoryEvent
from .permissions import can_delete_document


class DocumentTrashFixture:
    def setUp(self):
        super().setUp()
        media = self.enterContext(TemporaryDirectory(prefix='documents-trash-tests-'))
        self.enterContext(override_settings(MEDIA_ROOT=media))
        self.manager = User.objects.create_user(username='purge_manager')
        UserProfile.objects.filter(user=self.manager).update(role=UserProfile.Role.ADMIN)
        self.manager.refresh_from_db()
        self.folder = DocumentFolder.objects.create(name='Проверка корзины')
        for code, name, is_final in (
            ('IN_PROGRESS', 'В работе', False),
            ('CANCELLED', 'Отменена', True),
        ):
            TaskStatus.objects.get_or_create(code=code, defaults={'name': name, 'is_final': is_final})
        self.now = timezone.now()
        self.expired = self.now - timedelta(days=TRASH_RETENTION_DAYS + 2)

    def _upload(self, name):
        document = services.upload_document(
            self.folder, SimpleUploadedFile(f'{name}.txt', b'first version'),
            self.manager,
        )
        services.add_document_version(
            document, SimpleUploadedFile(f'{name}.txt', b'second version'),
            self.manager, comment='Обновили текст.',
        )
        return document

    def _trash_and_expire(self, document):
        services.trash_document(document, self.manager)
        Document.all_objects.filter(pk=document.pk).update(deleted_at=self.expired)
        document.refresh_from_db()
        return document

    def _assert_preserved(self, document, versions):
        self.assertEqual(list(document.versions.order_by('pk')), versions)
        for version, contents in zip(versions, (b'first version', b'second version'), strict=True):
            with version.file.storage.open(version.file.name) as stored:
                self.assertEqual(stored.read(), contents)
        self.assertFalse(DocumentHistoryEvent.objects.filter(
            document_name=document.name, action=DocumentHistoryEvent.Action.DOCUMENT_DELETED,
        ).exists())


class DocumentPurgeTests(DocumentTrashFixture, TestCase):
    def test_manual_purge_refuses_a_document_restored_after_it_was_read(self):
        stale = self._trash_and_expire(self._upload('Восстановленный'))
        versions = list(stale.versions.order_by('pk'))
        services.restore_document(stale, self.manager)

        with self.assertRaisesMessage(services.DocumentError, 'только документ из корзины'):
            services.purge_document(stale, self.manager)

        self.assertTrue(Document.objects.filter(pk=stale.pk).exists())
        self._assert_preserved(stale, versions)

    def test_manual_purge_rechecks_the_managers_current_rights(self):
        document = self._trash_and_expire(self._upload('Смена прав'))
        versions = list(document.versions.order_by('pk'))
        self.assertTrue(can_delete_document(document, self.manager))
        UserProfile.objects.filter(user=self.manager).update(role=UserProfile.Role.OTK)

        with self.assertRaisesMessage(services.DocumentError, 'Недостаточно прав'):
            services.purge_document(document, self.manager)

        self.assertTrue(Document.all_objects.filter(pk=document.pk).exists())
        self._assert_preserved(document, versions)

    def test_cleanup_skips_changed_and_removed_candidates_and_continues(self):
        restored = self._trash_and_expire(self._upload('Восстановили до блокировки'))
        retrash = self._trash_and_expire(self._upload('Снова отправили в корзину'))
        expired_again = self._trash_and_expire(self._upload('Изменилась старая дата'))
        gone = self._trash_and_expire(self._upload('Удалил другой работник'))
        eligible = self._trash_and_expire(self._upload('Удаляет команда'))
        preserved = {
            doc.pk: list(doc.versions.order_by('pk')) for doc in (restored, retrash, expired_again)
        }
        removed = list(gone.versions.all()) + list(eligible.versions.all())
        lock = services._lock_document

        def lock_after_change(candidate):
            # The automatic pass already selected the old rows. Apply the
            # intervening operation through its real service before its lock.
            with patch.object(services, '_lock_document', lock):
                if candidate.pk in preserved:
                    services.restore_document(candidate, self.manager)
                if candidate.pk in {retrash.pk, expired_again.pk}:
                    services.trash_document(candidate, self.manager)
                if candidate.pk == expired_again.pk:
                    Document.all_objects.filter(pk=candidate.pk).update(
                        deleted_at=self.expired + timedelta(days=1),
                    )
                if candidate.pk == gone.pk:
                    services.purge_document(candidate, self.manager)
            return lock(candidate)

        with self.captureOnCommitCallbacks(execute=True), patch.object(
            services, '_lock_document', side_effect=lock_after_change,
        ):
            self.assertEqual(services.purge_expired_trash(now=self.now), (1, 0))

        restored.refresh_from_db()
        self.assertIsNone(restored.deleted_at)
        retrash.refresh_from_db()
        self.assertGreater(retrash.deleted_at, self.expired)
        for document in (restored, retrash, expired_again):
            self._assert_preserved(document, preserved[document.pk])
        self.assertFalse(Document.all_objects.filter(pk__in=[gone.pk, eligible.pk]).exists())
        for version in removed:
            self.assertFalse(version.file.storage.exists(version.file.name))
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(services.purge_expired_trash(now=self.now), (1, 0))
        self.assertFalse(Document.all_objects.filter(pk=expired_again.pk).exists())
        self.assertEqual(services.purge_expired_trash(now=self.now), (0, 0))
        with self.assertRaisesMessage(services.DocumentError, 'Документ уже удалён'):
            services.purge_document(gone, self.manager)

    def test_cleanup_counts_task_records_and_rolls_back_a_protected_deletion(self):
        protected = self._upload('Существующая задача')
        collector_only = self._upload('Задачу видит коллектор')
        for document in (protected, collector_only):
            services.update_document_card(
                document, self.manager,
                review_date=timezone.localdate(), responsible=self.manager,
            )
        tasks = services.create_review_tasks()
        self.assertEqual(len(tasks), 2)
        preserved = {
            doc.pk: list(self._trash_and_expire(doc).versions.order_by('pk'))
            for doc in (protected, collector_only)
        }
        eligible = self._trash_and_expire(self._upload('Следующий документ'))
        can_purge = services.can_purge
        # A real related task protects the row even if the preliminary
        # existence check misses it. The history write must roll back.
        with self.captureOnCommitCallbacks(execute=True), patch.object(
            services, 'can_purge',
            side_effect=lambda document: document.pk == collector_only.pk or can_purge(document),
        ):
            self.assertEqual(services.purge_expired_trash(now=self.now), (1, 2))
        for document in (protected, collector_only):
            self._assert_preserved(document, preserved[document.pk])
        for task in tasks:
            task.refresh_from_db()
            self.assertEqual(task.status.code, 'CANCELLED')
        self.assertFalse(Document.all_objects.filter(pk=eligible.pk).exists())

    def test_purge_rollback_keeps_every_version_and_its_file(self):
        document = self._trash_and_expire(self._upload('Откат удаления'))
        versions = list(document.versions.order_by('pk'))
        with self.assertNoLogs('ecosystem.documents'), self.captureOnCommitCallbacks(execute=True) as callbacks:
            with self.assertRaisesMessage(RuntimeError, 'rollback'), transaction.atomic():
                self.assertEqual(services.purge_document(document, self.manager), self.folder)
                self.assertFalse(Document.all_objects.filter(pk=document.pk).exists())
                for version in versions:
                    self.assertTrue(version.file.storage.exists(version.file.name))
                raise RuntimeError('rollback')

        self.assertEqual(callbacks, [])
        self.assertTrue(Document.all_objects.filter(pk=document.pk).exists())
        self._assert_preserved(document, versions)

    def test_review_reminders_skip_a_document_trashed_after_selection(self):
        document = self._upload('Пересмотр перемещённого документа')
        services.update_document_card(
            document, self.manager, review_date=timezone.localdate(), responsible=self.manager,
        )
        versions = list(document.versions.order_by('pk'))
        lock = services._lock_document

        def lock_after_trash(candidate):
            with patch.object(services, '_lock_document', lock):
                services.trash_document(candidate, self.manager)
            return lock(candidate)

        with patch.object(services, '_lock_document', side_effect=lock_after_trash):
            self.assertEqual(services.create_review_tasks(), [])
        document.refresh_from_db()
        self.assertIsNotNone(document.deleted_at)
        self._assert_preserved(document, versions)


@skipUnlessDBFeature('has_select_for_update')
class DocumentPurgeConcurrencyTests(DocumentTrashFixture, TransactionTestCase):
    def test_cleanup_rereads_after_a_concurrent_restore(self):
        document = self._trash_and_expire(self._upload('Параллельное восстановление'))
        versions = list(document.versions.order_by('pk'))
        chosen = Barrier(2, timeout=10)
        worker_pid = Queue(maxsize=1)
        restoring_thread = current_thread()
        lock = services._lock_document

        def selected_before_lock(candidate):
            if current_thread() is not restoring_thread:
                self.assertEqual(candidate.pk, document.pk)
                self.assertEqual(candidate.deleted_at, self.expired)
                chosen.wait()
            return lock(candidate)

        def purge_on_another_connection():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '10s'")
                    cursor.execute('SELECT pg_backend_pid()')
                    worker_pid.put(cursor.fetchone()[0])
                return services.purge_expired_trash(now=self.now)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as pool, patch.object(
            services, '_lock_document', side_effect=selected_before_lock,
        ):
            with transaction.atomic():
                services.restore_document(document, self.manager)
                worker = pool.submit(purge_on_another_connection)
                chosen.wait()
                waiting_pid = worker_pid.get_nowait()
                deadline = monotonic() + 5
                with connection.cursor() as cursor:
                    while True:
                        cursor.execute(
                            'SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))', [waiting_pid],
                        )
                        if cursor.fetchone()[0]:
                            break
                        if monotonic() >= deadline:
                            self.fail('Очистка не ждёт блокировку восстановления.')
                        sleep(0.01)
            self.assertEqual(worker.result(timeout=10), (0, 0))

        self.assertTrue(Document.objects.filter(pk=document.pk).exists())
        self._assert_preserved(document, versions)
