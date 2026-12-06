from pathlib import Path
from stat import S_ISREG

from django.apps import apps
from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, models

from maintenance.database_transfer import UnsafePathError, normalize_relative_path


def _file_issue(storage, media_root, name):
    if not name or not name.strip():
        return 'пустой путь к файлу'
    if not isinstance(storage, FileSystemStorage):
        return 'требуется локальное файловое хранилище'
    try:
        # Validate the format but probe the exact name that Django would open.
        normalize_relative_path(name)
        path = Path(storage.path(name)).resolve()
        if not path.is_relative_to(media_root):
            return 'путь выходит за пределы MEDIA_ROOT'
        if not S_ISREG(path.stat().st_mode):
            return 'путь не указывает на обычный файл'
        with path.open('rb') as file:
            file.read(1)
    except (UnsafePathError, SuspiciousFileOperation, ValueError, RuntimeError):
        return 'некорректный путь к файлу'
    except FileNotFoundError:
        return 'файл отсутствует'
    except OSError:
        return 'файл недоступен для чтения'
    return None


class Command(BaseCommand):
    help = 'Проверяет все ссылки на файлы в восстановленной базе и MEDIA_ROOT. Ничего не изменяет.'

    def handle(self, *args, **options):
        if not settings.MEDIA_ROOT:
            raise CommandError('MEDIA_ROOT не задан.')
        try:
            media_root = Path(settings.MEDIA_ROOT).resolve(strict=True)
            if not media_root.is_dir():
                raise CommandError('MEDIA_ROOT не является каталогом.')
        except (OSError, ValueError, RuntimeError):
            raise CommandError('Каталог MEDIA_ROOT недоступен.') from None

        checked = errors = tombstones = 0
        for model in apps.get_models():
            for field in model._meta.local_concrete_fields:
                if isinstance(field, models.FileField):
                    field_checked, field_errors, field_tombstones = self._check_field(
                        model, field, media_root,
                    )
                    checked += field_checked
                    errors += field_errors
                    tombstones += field_tombstones
        self.stdout.write(
            f'Всего ссылок проверено: {checked}. Ошибок: {errors}. Аннулированных: {tombstones}.'
        )
        if errors:
            raise CommandError('Проверка ссылок на файлы не пройдена.')

    def _check_field(self, model, field, media_root):
        label = f'{model._meta.label}.{field.name}'
        rows = model._base_manager.order_by('pk')
        checked = errors = tombstones = 0
        try:
            # Deleting a chat file keeps a history row with deleted_at set.
            if label == 'boards.BoardCardFile.file':
                tombstones = rows.filter(deleted_at__isnull=False).count()
                rows = rows.filter(deleted_at__isnull=True)
            for pk, name in rows.values_list('pk', field.name).iterator(chunk_size=2000):
                checked += 1
                issue = _file_issue(field.storage, media_root, name)
                if issue:
                    errors += 1
                    self.stderr.write(f'{label} pk={pk!r}: {issue}.')
        except DatabaseError:
            raise CommandError(f'Не удалось прочитать ссылки {label} из базы.') from None
        self.stdout.write(
            f'{label}: ссылок проверено {checked}, ошибок {errors}, аннулированных {tombstones}.'
        )
        return checked, errors, tombstones
