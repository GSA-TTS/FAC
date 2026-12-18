import hashlib
import hmac
import time
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from dissemination.models import OneTimeAccess, TribalApiAccessKeyIds

TEST_SECRET = "test-secret"  # nosec
KEY_ID = "32_chars_fallback_secret_testing"
REPORT_ID = "2020-12-GSAFAC-1234567890"
URL = reverse("RequestFileAccess")


def sign(key_id, report_id, exp, secret=TEST_SECRET):
    return hmac.new(
        secret.encode(),
        f"{key_id}|{report_id}|{exp}".encode(),
        hashlib.sha256,
    ).hexdigest()


@override_settings(REQUEST_FILE_ACCESS_SECRET=TEST_SECRET)
class RequestFileAccessViewTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _post(self, key_id=KEY_ID, report_id=REPORT_ID, exp=None, sig=None):
        """
        By default, complete a valid post with signature and expiration.
        """
        exp = int(time.time()) + 60 if exp is None else exp
        sig = sign(key_id, report_id, exp) if sig is None else sig
        return self.client.post(
            URL,
            QUERY_STRING=(f"key_id={key_id}&report_id={report_id}&exp={exp}&sig={sig}"),
        )

    def _add_key(self, days_old=0):
        TribalApiAccessKeyIds.objects.create(
            email="example@example.com",
            key_id=KEY_ID,
            date_added=(timezone.now() - timedelta(days=days_old)).date(),
        )

    def test_valid_request_creates_one_time_access(self):
        self._add_key()
        response = self._post()
        self.assertEqual(response.status_code, 200)
        access = OneTimeAccess.objects.get()
        self.assertEqual(response.json()["access_uuid"], str(access.uuid))
        self.assertEqual(access.api_key_id, KEY_ID)
        self.assertEqual(access.report_id, REPORT_ID)

    def test_bad_signature_is_unauthorized(self):
        self._add_key()
        response = self._post(sig="0" * 64)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(OneTimeAccess.objects.count(), 0)

    def test_signature_for_different_report_is_unauthorized(self):
        self._add_key()
        sig = sign(KEY_ID, "2023-12-GSAFAC-0000000000", int(time.time()) + 60)
        response = self._post(sig=sig)
        self.assertEqual(response.status_code, 401)

    def test_expired_signature_is_unauthorized(self):
        self._add_key()
        exp = int(time.time()) - 10
        response = self._post(exp=exp, sig=sign(KEY_ID, REPORT_ID, exp))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(OneTimeAccess.objects.count(), 0)

    def test_non_numeric_exp_is_unauthorized(self):
        self._add_key()
        response = self._post(exp="abc", sig=sign(KEY_ID, REPORT_ID, "abc"))
        self.assertEqual(response.status_code, 401)

    def test_missing_secret_is_unauthorized(self):
        self._add_key()
        with override_settings(REQUEST_FILE_ACCESS_SECRET=""):  # nosec
            response = self._post()
        self.assertEqual(response.status_code, 401)

    def test_key_not_in_tribal_list_is_forbidden(self):
        response = self._post()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(OneTimeAccess.objects.count(), 0)

    def test_key_older_than_six_months_is_forbidden(self):
        self._add_key(days_old=181)
        response = self._post()
        self.assertEqual(response.status_code, 403)
        self.assertEqual(OneTimeAccess.objects.count(), 0)

    def test_key_just_inside_six_months_is_allowed(self):
        self._add_key(days_old=179)
        response = self._post()
        self.assertEqual(response.status_code, 200)
