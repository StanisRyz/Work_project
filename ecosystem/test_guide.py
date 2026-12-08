import json

from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import UserProfile
from acts.models import Act, ActHistoryEvent
from notifications.models import Notification
from smk.models import SmkSource
from tasks.models import Task

from .guide_catalog import ROLES, WORK, ROOT, catalog


class GuideCatalogTests(SimpleTestCase):
    def test_all_material_has_local_assets_and_valid_routes(self):
        scenarios = catalog()
        self.assertEqual(set(UserProfile.Role.values) - ROLES.keys(), set())
        all_slugs = [
            item['slug']
            for source in ('scenarios.json', 'operations.json')
            for item in json.loads((ROOT / source).read_text(encoding='utf-8'))
        ]
        self.assertCountEqual(all_slugs, scenarios.keys())
        self.assertEqual(set(scenario['work'] for scenario in scenarios.values()), set(WORK))
        self.assertGreaterEqual(len(scenarios), 10)
        for slug, scenario in scenarios.items():
            with self.subTest(slug=slug):
                self.assertTrue(set(scenario['roles']) <= ROLES.keys())
                self.assertTrue(set(scenario['related']) <= scenarios.keys())
                if scenario.get('live'):
                    self.assertTrue(reverse(scenario['live']['url']).startswith('/'))
                self.assertGreaterEqual(len(scenario['steps']), 3)
                for step in scenario['steps']:
                    shot = step['shot']
                    self.assertTrue(step['body'])
                    if not shot:
                        continue
                    self.assertTrue(shot['alt'] and shot['target'])
                    self.assertRegex(shot['path'], r'^images/guide/[a-z0-9-]+\.webp$')
                    self.assertTrue(finders.find(shot['path']), shot['path'])
                    for center, size in ((shot['x'], shot['w']), (shot['y'], shot['h'])):
                        self.assertGreater(size, 0)
                        self.assertGreaterEqual(center - size / 2, -0.02)
                        self.assertLessEqual(center + size / 2, 100.02)


class GuidePageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.employee = User.objects.create_user('guide_employee')
        cls.employee.userprofile.role = UserProfile.Role.SKL
        cls.employee.userprofile.save(update_fields=['role'])
        cls.no_role = User.objects.create_user('guide_no_profile')
        cls.no_role.userprofile.delete()

    def test_navigation_and_guide_are_available_to_any_signed_in_employee(self):
        index = reverse('guide:index')
        scenario = reverse('guide:scenario', args=['act-ko'])
        for url in (index, scenario):
            self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")
        for user in (self.employee, self.no_role):
            self.client.force_login(user)
            self.assertContains(self.client.get(reverse('dashboard:home')), f'href="{index}"')
            response = self.client.get(index)
            self.assertContains(response, 'Пособие')
            self.assertContains(response, 'Проработать акт РЛ через Решение и Анализ')
            self.assertContains(self.client.get(scenario), 'Учебные снимки')

    def test_each_profile_role_can_read_the_same_guide(self):
        self.client.force_login(self.employee)
        for code in UserProfile.Role.values:
            with self.subTest(role=code):
                UserProfile.objects.filter(user=self.employee).update(role=code)
                response = self.client.get(reverse('guide:scenario', args=['admin-named']))
                self.assertContains(response, 'Настроить именных ответственных за акты')

    def test_search_and_filters_do_not_grant_actual_permissions(self):
        self.client.force_login(self.employee)
        index = reverse('guide:index')
        response = self.client.get(index, {'work': 'acts', 'role': 'ko_mp', 'q': 'ДЕФЕКТЫ'})
        self.assertContains(response, 'Принять решение КО')
        self.assertNotContains(response, 'Создать запись СМК с готовым мероприятием')
        response = self.client.get(index, {'work': 'tasks', 'role': 'skl', 'q': 'вложения'})
        self.assertContains(response, 'Выполнить задачу')
        self.assertContains(self.client.get(index, {'q': 'zzzнесуществующий'}), 'Сценариев по выбранным условиям пока нет')
        route = reverse('admin:acts_actworkflowrouting_changelist')
        self.assertIn(self.client.get(route).status_code, (302, 403))
        scenario = reverse('guide:scenario', args=['admin-named'])
        self.assertNotContains(self.client.get(scenario, {'mode': 'text'}), f'href="{route}"')
        administrator = User.objects.create_superuser('guide_administrator')
        self.client.force_login(administrator)
        self.assertContains(self.client.get(scenario, {'mode': 'text'}), f'href="{route}"')

    def test_sections_and_search_state_link_to_the_right_instructions(self):
        self.client.force_login(self.employee)
        index = reverse('guide:index')
        self.assertContains(self.client.get(index), 'Начать знакомство')
        scenario = reverse('guide:scenario', args=['protocol-sign'])
        filters = {'role': 'protocol_signer', 'work': 'protocols', 'q': 'редакция'}
        filtered = self.client.get(index, filters)
        self.assertContains(filtered, 'Принять решение КО', count=0)
        self.assertContains(filtered, 'Согласовать или вернуть протокол')
        self.assertContains(filtered, 'href="#guide-work-protocols"')
        response = self.client.get(scenario, filters)
        self.assertContains(response, 'Результаты поиска')
        self.assertEqual(response.context['filter_query'], filtered.context['filter_query'])
        self.assertContains(response, 'href="#guide-step-2"')
        self.assertContains(self.client.get(scenario, {**filters, 'mode': 'text'}), 'Согласовать или вернуть протокол')

    def test_text_only_instruction_does_not_offer_an_absent_training_frame(self):
        self.client.force_login(self.employee)
        response = self.client.get(reverse('guide:scenario', args=['admin-references']))
        self.assertContains(response, 'Вести справочники')
        self.assertContains(response, 'href="#guide-step-2"')
        self.assertNotContains(response, 'Тренажёр со снимками')
        self.assertNotContains(response, '/static/js/guide.js')

    def test_text_version_and_unknown_scenario(self):
        self.client.force_login(self.employee)
        url = reverse('guide:scenario', args=['smk-delegate'])
        regular = self.client.get(url)
        self.assertContains(regular, 'data-guide-step')
        self.assertContains(regular, '/static/js/guide.js')
        first = catalog()['smk-delegate']['steps'][0]['shot']
        self.assertContains(regular, f"--spot-x:{first['x']}%;--spot-y:{first['y']}%")
        text = self.client.get(url, {'mode': 'text'})
        self.assertContains(text, 'Подтвердите назначение')
        self.assertContains(text, 'Ожидает разработки КМ')
        self.assertContains(text, f'href="{reverse("smk:list")}"')
        self.assertNotContains(text, '/static/js/guide.js')
        self.assertNotContains(text, '/static/images/guide/')
        self.assertEqual(self.client.get(reverse('guide:scenario', args=['unknown'])).status_code, 404)

    def test_training_routes_are_read_only(self):
        self.client.force_login(self.employee)
        objects = (Act, ActHistoryEvent, Task, SmkSource, Notification)
        before = [model.objects.count() for model in objects]
        for url in (reverse('guide:index'), reverse('guide:scenario', args=['admin-named'])):
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertEqual(self.client.head(url).status_code, 200)
            self.assertEqual(self.client.post(url, {'enabled': 'on'}).status_code, 405)
        self.assertEqual([model.objects.count() for model in objects], before)
