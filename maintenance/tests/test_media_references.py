from io import StringIO
from os import sep
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from acts.models import Act, ActAttachment
from boards.services import (
    archive_board,
    complete_card,
    create_board,
    create_card,
    delete_card_file,
    post_card_comment,
)
from documents.models import DocumentFolder
from documents.services import add_document_version, trash_document, upload_document
from protocols.models import Protocol, ProtocolAttachment, ProtocolType
from references.models import ActStatus, TaskStatus
from tasks.models import Task, TaskAttachment


def make_media_fixture():
    """Synthetic files from every field, including archive and trash rows."""
    user = User.objects.create_user(username='synthetic_media_operator', is_superuser=True)
    act_status, _ = ActStatus.objects.get_or_create(
        code='ARCHIVED', defaults={'name': 'Архив', 'is_final': True},
    )
    for code, name, is_final in (
        ('IN_PROGRESS', 'В работе', False),
        ('COMPLETED', 'Выполнена', True),
        ('CANCELLED', 'Отменена', True),
    ):
        TaskStatus.objects.get_or_create(code=code, defaults={'name': name, 'is_final': is_final})
    act = Act.objects.create(created_by=user, status=act_status, nomenclature='Синтетический акт')
    protocol_type = ProtocolType.objects.create(code='MEDIA_TEST', name='Проверка файлов')
    protocol = Protocol.objects.create(
        protocol_type=protocol_type, number=1, author=user, status=Protocol.Status.ARCHIVED,
    )
    board = create_board(name='Проверка файлов', code='MEDIA', owner=user, actor=user)
    card = create_card(
        board.sub_boards.get(), actor=user, title='Синтетическая карточка',
        due_date=timezone.localdate(), assignee_ids=[user.pk],
    )
    message = post_card_comment(
        card, actor=user, text='Синтетические файлы',
        files=[SimpleUploadedFile('kept.txt', b'kept'), SimpleUploadedFile('removed.txt', b'removed')],
    )
    board_file, tombstone = message.files.order_by('pk')
    delete_card_file(tombstone, actor=user)
    tombstone.refresh_from_db()
    folder = DocumentFolder.objects.create(name='Проверка файлов')
    document = upload_document(folder, SimpleUploadedFile('old.txt', b'old'), user)
    current = add_document_version(
        document, SimpleUploadedFile('current.txt', b'current'), user, comment='Смена версии.',
    )
    historical = document.versions.get(number=1)
    trashed = upload_document(folder, SimpleUploadedFile('trash.txt', b'trash'), user)
    trash_document(trashed, user)
    trashed.refresh_from_db()
    files = {
        'act': ActAttachment.objects.create(
            act=act, file=SimpleUploadedFile('act.txt', b'act'), original_name='act.txt',
        ),
        'protocol': ProtocolAttachment.objects.create(
            protocol=protocol, file=SimpleUploadedFile('protocol.txt', b'protocol'),
            original_name='protocol.txt',
        ),
        'task': TaskAttachment.objects.create(
            task=Task.objects.get(board_card=card), file=SimpleUploadedFile('task.txt', b'task'),
            original_name='task.txt',
        ),
        'board': board_file,
        'historical': historical,
        'current': current,
        'trash': trashed.current_version,
    }
    complete_card(card, actor=user, execution_comment='Проверили файлы.')
    archive_board(board, actor=user)
    files['task'].refresh_from_db()
    return files, tombstone


class MediaReferenceTests(TestCase):
    def setUp(self):
        workspace = Path(self.enterContext(TemporaryDirectory(prefix='media-references-')))
        self.root = workspace / 'media'
        self.root.mkdir()
        self.enterContext(override_settings(MEDIA_ROOT=self.root))
        with self.captureOnCommitCallbacks(execute=True):
            self.files, self.tombstone = make_media_fixture()
        self.out = StringIO()
        self.errors = StringIO()

    def _run_check(self):
        call_command('check_media_references', stdout=self.out, stderr=self.errors)

    def _row_label(self, row):
        return f'{row._meta.label}.file pk={row.pk}'

    def test_checks_every_file_field_and_keeps_stored_files_intact(self):
        before = {
            entry.file.name: Path(entry.file.path).read_bytes() for entry in self.files.values()
        }

        self._run_check()

        self.assertIn('Всего ссылок проверено: 7. Ошибок: 0. Аннулированных: 1.', self.out.getvalue())
        self.assertEqual(self.errors.getvalue(), '')
        for field in sorted({f'{entry._meta.label}.file' for entry in self.files.values()}):
            self.assertIn(f'{field}: ссылок проверено ', self.out.getvalue())
        for key, contents in before.items():
            self.assertEqual((self.root / key).read_bytes(), contents)

    def test_reports_missing_files_across_all_models_in_one_pass(self):
        for entry in self.files.values():
            Path(entry.file.path).unlink()

        with self.assertRaises(CommandError):
            self._run_check()

        for entry in self.files.values():
            self.assertIn(f'{self._row_label(entry)}: файл отсутствует.', self.errors.getvalue())
            self.assertNotIn(entry.file.name, self.errors.getvalue())
        self.assertIn('Ошибок: 7. Аннулированных: 1.', self.out.getvalue())

    def test_requires_a_path_on_active_rows_and_skips_only_cancelled_links(self):
        active = self.files['board']
        type(active).objects.filter(pk=active.pk).update(file='')
        type(active).objects.filter(pk=self.tombstone.pk).update(file='removed/file.txt')

        with self.assertRaises(CommandError):
            self._run_check()

        self.assertEqual(self.errors.getvalue(), f'{self._row_label(active)}: пустой путь к файлу.\n')
        self.assertIn('Ошибок: 1. Аннулированных: 1.', self.out.getvalue())

    def test_checks_the_exact_storage_name_without_a_normalized_fallback(self):
        entry = self.files['act']
        wrong_names = [' ' + entry.file.name]
        if sep == '/':
            wrong_names.append(entry.file.name.replace('/', '\\'))
        for name in wrong_names:
            with self.subTest(name=name):
                type(entry).objects.filter(pk=entry.pk).update(file=name)
                self.errors.seek(0)
                self.errors.truncate(0)
                with self.assertRaises(CommandError):
                    self._run_check()
                self.assertIn(f'{self._row_label(entry)}: файл отсутствует.', self.errors.getvalue())

    def test_rejects_paths_outside_media_without_printing_them(self):
        entry = self.files['act']
        outside = self.root.with_name('outside.txt')
        outside.write_bytes(b'isolated fixture outside media')
        for name in ('../outside.txt', str(outside)):
            with self.subTest(name=name):
                type(entry).objects.filter(pk=entry.pk).update(file=name)
                self.errors.truncate(0)
                self.errors.seek(0)
                with self.assertRaises(CommandError):
                    self._run_check()
                self.assertIn(f'{self._row_label(entry)}: некорректный путь', self.errors.getvalue())
                self.assertNotIn(name, self.errors.getvalue())

    def test_does_not_open_a_file_through_an_external_symlink(self):
        entry = self.files['act']
        outside = self.root.with_name('outside.txt')
        outside.write_bytes(b'isolated fixture outside media')
        link = self.root / 'linked.txt'
        try:
            link.symlink_to(outside)
        except (NotImplementedError, OSError):
            self.skipTest('Создание символьной ссылки недоступно.')
        type(entry).objects.filter(pk=entry.pk).update(file=link.name)

        with self.assertRaises(CommandError):
            self._run_check()

        self.assertIn(f'{self._row_label(entry)}: путь выходит за пределы MEDIA_ROOT.', self.errors.getvalue())
        self.assertNotIn(str(outside), self.errors.getvalue())

    def test_reports_unreadable_files_without_showing_operating_system_details(self):
        entry = self.files['act']
        inaccessible = Path(entry.file.path).resolve()
        open_file = Path.open

        def guarded_open(path, *args, **kwargs):
            if path == inaccessible:
                raise PermissionError(f'synthetic failure for {inaccessible}')
            return open_file(path, *args, **kwargs)

        with patch.object(Path, 'open', guarded_open), self.assertRaises(CommandError):
            self._run_check()

        self.assertIn(f'{self._row_label(entry)}: файл недоступен для чтения.', self.errors.getvalue())
        self.assertNotIn(str(inaccessible), self.errors.getvalue())
