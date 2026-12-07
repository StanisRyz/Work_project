"""Dashboard destinations in menu order, each using its owning section’s read permission."""

from django.urls import reverse
from django.utils.functional import SimpleLazyObject

from boards.permissions import can_use_boards, can_use_requests
from disposal.permissions import can_view_disposal
from documents.permissions import can_view_documents


def _always(user):
    """Open to every authenticated user — the rule the section's own view applies."""
    return bool(getattr(user, 'is_authenticated', False))


# `icon` names a `<symbol>` in `includes/navigation_icons.html`.
# It is not a permission, and it is read nowhere but the template.
QUICK_ACCESS_SECTIONS = (
    {
        'code': 'acts',
        'group': 'Качество',
        'label': 'Акты',
        'description': 'Создание и просмотр актов',
        'url_name': 'acts:list',
        'icon': 'acts',
        'is_visible': _always,
    },
    {
        'code': 'protocols',
        'group': 'Качество',
        'label': 'Протоколы',
        'description': 'Протоколы проверок и совещаний',
        'url_name': 'protocols:list',
        'icon': 'protocols',
        'is_visible': _always,
    },
    {
        'code': 'smk',
        'group': 'Качество',
        'label': 'СМК',
        'description': 'Процессы и документы системы качества',
        'url_name': 'smk:list',
        'icon': 'smk',
        'is_visible': _always,
    },
    {
        'code': 'tasks',
        'group': 'Качество',
        'label': 'Задачи',
        'description': 'Мои задачи и поручения',
        'url_name': 'tasks:list',
        'icon': 'tasks',
        'is_visible': _always,
    },
    {
        'code': 'disposal',
        'group': 'Качество',
        'label': 'Утилизация МП',
        'description': 'Реестр утилизации МП',
        'url_name': 'disposal:list',
        'icon': 'disposal',
        'is_visible': can_view_disposal,
    },
    {
        'code': 'winding',
        'active_page': 'calculator',
        'group': 'Калькуляторы',
        'label': 'Время навивки',
        'description': 'Калькулятор времени навивки',
        'url_name': 'calculator:page',
        'icon': 'winding',
        'is_visible': _always,
    },
    {
        'code': 'cutting',
        'active_page': 'plate_cutting',
        'group': 'Калькуляторы',
        'label': 'Рубка пластин',
        'description': 'Калькулятор рубки пластин',
        'url_name': 'plate_cutting:page',
        'icon': 'calculator',
        'is_visible': _always,
    },
    {
        'code': 'documents',
        'group': 'Работа',
        'label': 'Документация',
        'description': 'Нормативные и справочные документы',
        'url_name': 'documents:browse',
        'icon': 'documents',
        'is_visible': can_view_documents,
    },
    {
        'code': 'boards',
        'group': 'Работа',
        'label': 'Доски',
        'description': 'Канбан-доски отделов',
        'url_name': 'boards:list',
        'icon': 'boards',
        'is_visible': can_use_boards,
    },
    {
        # «Заявки»: file a request to a board that takes them, and follow
        # one's own — for every active employee while some board does.
        'code': 'requests',
        'group': 'Работа',
        'label': 'Заявки',
        'description': 'Подать заявку на доску и следить за ней',
        'url_name': 'boards:requests',
        'icon': 'requests',
        'is_visible': can_use_requests,
    },
)


def get_quick_access_sections(user):
    """The sections this user may open, in declaration order, with resolved URLs."""
    return [
        {
            'code': section['code'],
            'active_page': section.get('active_page', section['code']),
            'label': section['label'],
            'description': section['description'],
            'icon': section['icon'],
            'group': section['group'],
            'url': reverse(section['url_name']),
        }
        for section in QUICK_ACCESS_SECTIONS
        if section['is_visible'](user)
    ]


def navigation_sections_context(request):
    """Share the home tiles' destinations with the menus without querying for fragments."""
    return {'quick_access_sections': SimpleLazyObject(lambda: get_quick_access_sections(request.user))}
