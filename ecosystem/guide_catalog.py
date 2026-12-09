"""Read-only training material shared by the guide views and tests."""

import json
import re
from functools import lru_cache
from pathlib import Path

from accounts.models import UserProfile

ROOT = Path(__file__).with_name('guide_data')
START = 'first-day'
WORK = {
    'start': 'Первый день',
    'acts': 'Обычные акты',
    'protocols': 'Протоколы',
    'smk': 'СМК',
    'disposal': 'Утилизация МП',
    'tasks': 'Задачи',
    'documents': 'Документация',
    'boards': 'Доски',
    'requests': 'Заявки',
    'winding': 'Навивка',
    'plate': 'Рубка пластин',
    'common': 'Работа в системе',
    'admin': 'Администрирование',
}
PROFILE_ROLES = dict(UserProfile.Role.choices)
WORK_ROLES = {
    'named': 'Именной ответственный',
    'assignee': 'Исполнитель задачи',
    'protocol_author': 'Автор / секретарь протокола',
    'protocol_signer': 'Согласующий протокол',
    'document_reader': 'Читатель документа',
    'document_editor': 'Ответственный за документацию',
    'document_signer': 'Согласующий версию',
    'document_ack': 'Получатель ознакомления',
    'board_reader': 'Читатель доски',
    'board_member': 'Участник доски',
    'board_manager': 'Управляющий доской',
    'request_author': 'Заявитель',
    'request_handler': 'Обработчик заявок',
    'bug_responsible': 'Ответственный за ошибки',
}
ROLES = {**PROFILE_ROLES, **WORK_ROLES}


def search_words(text):
    return re.findall(r'\w+', text.casefold().replace('ё', 'е'))


def _read_catalog_file(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def matches_search(scenario, words):
    # A short workshop or role code («МП», «ТО», «КО») is a word in its own
    # right. Longer entries match parts of words, e.g. «навив» → «навивка».
    vocabulary = scenario['search_words']
    return all(
        word in vocabulary if len(word) <= 2 else any(word in term for term in vocabulary)
        for word in words
    )


@lru_cache(maxsize=1)
def catalog():
    frames = {**_read_catalog_file('frames.json'), **_read_catalog_file('operations-frames.json')}
    scenarios = [*_read_catalog_file('scenarios.json'), *_read_catalog_file('operations.json')]
    for scenario in scenarios:
        scenario['work_label'] = WORK[scenario['work']]
        scenario['role_labels'] = [ROLES[role] for role in scenario['roles']]
        search_parts = [
            scenario['title'], scenario['summary'], scenario['work_label'],
            *scenario['role_labels'], *scenario.get('keywords', ()),
            scenario.get('beginner', {}).get('before', ''),
        ]
        for step in scenario['steps']:
            frame = step.get('frame')
            step['shot'] = frames[frame] if frame else None
            beginner = step.get('beginner', {})
            step['practice_target'] = bool(frame) and beginner.get('practice') is not False
            search_parts.extend((
                step['title'], step['body'], *step.get('checks', ()), step.get('handoff', ''),
                beginner.get('expected', ''), beginner.get('if_stuck', ''),
            ))
        scenario['has_frames'] = any(step['shot'] for step in scenario['steps'])
        scenario['has_practice'] = any(step['practice_target'] for step in scenario['steps'])
        scenario['search_words'] = set(search_words(' '.join(search_parts)))
    return {scenario['slug']: scenario for scenario in scenarios}
