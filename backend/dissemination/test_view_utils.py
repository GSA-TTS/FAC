from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from dissemination.views.utils import include_private_results, to_date


class ViewUtilityTests(SimpleTestCase):
    @patch("dissemination.views.utils.can_read_tribal")
    def test_anonymous_user_cannot_include_private_results(self, can_read_tribal):
        request = SimpleNamespace(user=SimpleNamespace(is_authenticated=False))
        self.assertFalse(include_private_results(request))
        can_read_tribal.assert_not_called()

    @patch("dissemination.views.utils.can_read_tribal")
    def test_authenticated_user_needs_tribal_permission(self, can_read_tribal):
        request = SimpleNamespace(user=SimpleNamespace(is_authenticated=True))
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                can_read_tribal.return_value = allowed
                self.assertEqual(include_private_results(request), allowed)
                can_read_tribal.assert_called_with(request.user)

    def test_to_date_parses_iso_date(self):
        self.assertEqual(to_date("2024-02-29"), date(2024, 2, 29))

    def test_to_date_rejects_invalid_date(self):
        with self.assertRaises(ValueError):
            to_date("2025-02-29")
