from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, override_settings

from support.models.maintenance_banner import MaintenanceBanner


class MaintenanceBannerTests(SimpleTestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)

    def test_active_banner_respects_schedule_and_master_toggle(self):
        past = self.now - timedelta(hours=1)
        future = self.now + timedelta(hours=1)
        cases = (
            (False, None, None, False),
            (True, None, None, True),
            (True, future, None, False),
            (True, None, past, False),
            (True, past, future, True),
            (True, self.now, future, True),
            (True, past, self.now, True),
        )
        with patch(
            "support.models.maintenance_banner.timezone.now", return_value=self.now
        ):
            for enabled, start, end, expected in cases:
                with self.subTest(enabled=enabled, start=start, end=end):
                    banner = MaintenanceBanner(
                        is_active=enabled, start_time=start, end_time=end
                    )
                    self.assertEqual(banner.is_currently_active, expected)

    @override_settings(TIME_ZONE="UTC", USE_TZ=True, LANGUAGE_CODE="en-us")
    def test_display_message_prefers_custom_message(self):
        banner = MaintenanceBanner(
            message="Scheduled update",
            start_time=self.now,
            end_time=self.now + timedelta(hours=1),
        )
        self.assertEqual(banner.display_message, "Scheduled update")

    @override_settings(TIME_ZONE="UTC", USE_TZ=True, LANGUAGE_CODE="en-us")
    def test_display_message_for_scheduled_maintenance(self):
        banner = MaintenanceBanner(
            start_time=self.now,
            end_time=self.now + timedelta(hours=1),
        )
        self.assertEqual(
            banner.display_message,
            "FAC.gov will be performing maintenance from Jan. 1, 2026, 12:00 p.m. "
            "to Jan. 1, 2026, 1:00 p.m. UTC. During this period, the entire website "
            "will be unavailable.",
        )

    def test_display_message_without_schedule(self):
        self.assertEqual(
            MaintenanceBanner().display_message,
            "FAC.gov is currently performing maintenance. Some services may be unavailable.",
        )

    def test_clean_rejects_invalid_end_times(self):
        for end in (self.now, self.now - timedelta(hours=1)):
            with self.subTest(end=end):
                banner = MaintenanceBanner(pk=1, start_time=self.now, end_time=end)
                with self.assertRaises(ValidationError) as error:
                    banner.clean()
                self.assertEqual(
                    error.exception.message_dict,
                    {"end_time": ["End time must be after start time."]},
                )

    @patch(
        "support.models.maintenance_banner.MaintenanceBanner.objects.exists",
        return_value=True,
    )
    def test_clean_rejects_second_banner(self, exists):
        with self.assertRaisesMessage(
            ValidationError, "Only one Maintenance Banner instance is allowed."
        ):
            MaintenanceBanner().clean()
        exists.assert_called_once_with()
        MaintenanceBanner(pk=1).clean()

    def test_str_reflects_active_state(self):
        self.assertEqual(
            str(MaintenanceBanner(is_active=True)), "Maintenance Banner (Active)"
        )
        self.assertEqual(
            str(MaintenanceBanner(is_active=False)), "Maintenance Banner (Inactive)"
        )
