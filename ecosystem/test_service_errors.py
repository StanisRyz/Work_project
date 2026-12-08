from django.contrib.auth.models import User
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.views.defaults import server_error

from . import error_views


@override_settings(DEBUG=False, REALTIME_ENABLED=False)
class ServiceErrorPagesTests(TestCase):
    def assert_public_error(self, response, status, message):
        self.assertContains(response, message, status_code=status)
        for marker in ('data-sidebar-toggle', 'data-notification-menu', 'data-quick-search', 'private-details'):
            self.assertNotContains(response, marker, status_code=status)

    def test_denial_and_missing_routes_keep_status_without_private_names(self):
        user = User.objects.create_user('private-details')
        self.client.force_login(user)

        denied = reverse('documents:system_upload', args=['acts', 1])
        self.assert_public_error(self.client.get(denied), 403, 'Доступ ограничен')
        self.assert_public_error(self.client.get('/private-details/'), 404, 'Страница недоступна')

    def test_csrf_middleware_keeps_forbidden_status_and_disables_caching(self):
        response = Client(enforce_csrf_checks=True).post(reverse('accounts:login'))
        self.assert_public_error(response, 403, 'Форма не отправлена')
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_status_rendering_does_not_evaluate_request_context(self):
        user = User.objects.create_user('private-details')
        request = RequestFactory().get("/")
        request.user = user

        with self.assertNumQueries(0):
            responses = (
                error_views.permission_denied(request, 'private-details'),
                error_views.page_not_found(request, 'private-details'),
                error_views.csrf_failure(request, reason='private-details'),
                server_error(request),
            )

        self.assert_public_error(responses[0], 403, 'Доступ ограничен')
        self.assert_public_error(responses[1], 404, 'Страница недоступна')
        self.assert_public_error(responses[2], 403, 'Форма не отправлена')
        self.assert_public_error(responses[3], 500, 'Ошибка системы')
