from unittest.mock import Mock, patch

from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase

from audit.exceptions import SessionExpiredException, SessionWarningException
from config.middleware import (
    LOCAL_FILENAME,
    S3_FILENAME,
    HandleSessionException,
    MaintenanceCheck,
    change_maintenance,
    is_maintenance_on,
)


class MaintenanceCheckTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.response = HttpResponse("OK")
        self.get_response = Mock(return_value=self.response)
        self.middleware = MaintenanceCheck(self.get_response)

    @patch("config.middleware.is_maintenance_on")
    def test_sprite_bypasses_maintenance_check(self, is_maintenance_on):
        request = self.factory.get("/icons/sprite.svg")
        self.assertIs(self.middleware(request), self.response)
        self.get_response.assert_called_once_with(request)
        is_maintenance_on.assert_not_called()

    @patch("config.middleware.is_maintenance_on", return_value=True)
    def test_enabled_maintenance_redirects_site_requests(self, is_maintenance_on):
        response = self.middleware(self.factory.get("/dissemination/search/"))
        self.assertRedirects(response, "/maintenance", fetch_redirect_response=False)
        self.get_response.assert_not_called()

    @patch("config.middleware.is_maintenance_on", return_value=True)
    def test_maintenance_page_remains_accessible(self, is_maintenance_on):
        request = self.factory.get("/maintenance")
        self.assertIs(self.middleware(request), self.response)
        self.get_response.assert_called_once_with(request)

    @patch("config.middleware.is_maintenance_on", return_value=False)
    def test_disabled_maintenance_redirects_maintenance_page(self, is_maintenance_on):
        response = self.middleware(self.factory.get("/maintenance"))
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.get_response.assert_not_called()

    @patch("config.middleware.is_maintenance_on", return_value=False)
    def test_disabled_maintenance_allows_site_requests(self, is_maintenance_on):
        request = self.factory.get("/dissemination/search/")
        self.assertIs(self.middleware(request), self.response)
        self.get_response.assert_called_once_with(request)


class MaintenanceStorageTests(SimpleTestCase):
    @patch("config.middleware.file_exists", return_value=True)
    def test_maintenance_status_checks_marker_file(self, file_exists):
        self.assertTrue(is_maintenance_on())
        file_exists.assert_called_once_with(S3_FILENAME, show_warning=False)

    @patch("config.middleware.boto3.client")
    def test_enable_maintenance_creates_marker(self, client):
        change_maintenance(True)
        client.return_value.put_object.assert_called_once_with(
            Bucket=settings.AWS_PRIVATE_STORAGE_BUCKET_NAME,
            Body=LOCAL_FILENAME,
            Key=S3_FILENAME,
        )
        client.return_value.delete_object.assert_not_called()

    @patch("config.middleware.file_exists")
    @patch("config.middleware.boto3.client")
    def test_disable_maintenance_deletes_marker_only_if_present(
        self, client, file_exists
    ):
        file_exists.return_value = False
        change_maintenance(False)
        client.return_value.delete_object.assert_not_called()

        file_exists.return_value = True
        change_maintenance(False)
        client.return_value.delete_object.assert_called_once_with(
            Bucket=settings.AWS_PRIVATE_STORAGE_BUCKET_NAME, Key=S3_FILENAME
        )


class HandleSessionExceptionTests(SimpleTestCase):
    @patch("config.middleware.render")
    def test_known_session_errors_render_home_with_expected_context(self, render):
        request = RequestFactory().get("/")
        middleware = HandleSessionException(Mock())
        for exception, expected in (
            (SessionExpiredException(), {"session_expired": True}),
            (SessionWarningException(), {"show_session_warning_banner": True}),
        ):
            with self.subTest(exception=exception):
                self.assertIs(
                    middleware.process_exception(request, exception),
                    render.return_value,
                )
                render.assert_called_with(request, "home.html", expected)

    @patch("config.middleware.render")
    def test_unrelated_exception_is_not_handled(self, render):
        middleware = HandleSessionException(Mock())
        self.assertIsNone(
            middleware.process_exception(RequestFactory().get("/"), ValueError())
        )
        render.assert_not_called()

    def test_normal_request_passes_through(self):
        request = RequestFactory().get("/")
        get_response = Mock(return_value=HttpResponse("OK"))
        self.assertIs(
            HandleSessionException(get_response)(request), get_response.return_value
        )
        get_response.assert_called_once_with(request)
