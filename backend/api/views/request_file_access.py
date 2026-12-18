from datetime import timedelta
import hashlib
import hmac
import logging
import time
from typing import List
import uuid

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from dissemination.models import OneTimeAccess, TribalApiAccessKeyIds

logger = logging.getLogger(__name__)

API_KEY_HEADER = "HTTP_X_API_USER_ID"
KEY_MAX_AGE = timedelta(days=180)  # 6 months. Ish.


class RequestFileAccessView(APIView):
    """
    Django side of the PostgREST function `api_vX.request_file_access(report_id)`.
    To trust a redirect from that function, it passes a signature that we verify with a shared secret key.

    If the caller's API key user (x-api-user-id header) is in TribalApiAccessKeyIds and
    was added within the last ~6 months, create a OneTimeAccess record and return
    its UUID. The UUID is redeemed via `OneTimeAccessDownloadView`. The API key itself was verified in PostgREST.
    """

    authentication_classes: List[BaseAuthentication] = []
    permission_classes: List[BasePermission] = []

    @staticmethod
    def _signature_is_valid(api_user_uuid, report_id, exp, sig):
        """
        Verify the HMAC-SHA256 signature created by the PostgREST redirect in
        `api_v1_1_0.request_file_access()` over "key_id|report_id|exp".
        """
        secret = settings.REQUEST_FILE_ACCESS_SECRET
        if not (secret and api_user_uuid and report_id and exp and sig):
            return False
        try:
            if int(exp) < int(time.time()):
                return False
        except ValueError:
            return False
        expected = hmac.new(
            secret.encode(),
            f"{api_user_uuid}|{report_id}|{exp}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, sig)

    def post(self, request):
        # The redirect from the API carries a signed, short-lived query string.
        params = request.query_params
        report_id = params.get("report_id")
        api_key_id = params.get("key_id")
        if not self._signature_is_valid(
            api_key_id, report_id, params.get("exp"), params.get("sig")
        ):
            return Response(
                {"error": "Invalid or expired signature"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not report_id or not isinstance(report_id, str):
            return Response(
                {"error": "report_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the added date of the key from TribalApiAccessKeyIds, if it exists at all
        date_key_added = (
            TribalApiAccessKeyIds.objects.filter(key_id=api_key_id)
            .values_list("date_added", flat=True)
            .first()
            if api_key_id
            else None
        )
        # Check if the key is missing or too old (expired)
        cutoff = (timezone.now() - KEY_MAX_AGE).date()
        is_key_expired = date_key_added is not None and date_key_added < cutoff

        # Err if either the key is not on the list, or if it's expired.
        if date_key_added is None or is_key_expired:
            return Response(
                {"error": "Unauthorized access or key older than 6 months"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Equivalent to Postgres' gen_random_uuid()
        access_uuid = uuid.uuid4()
        OneTimeAccess.objects.create(
            uuid=access_uuid, api_key_id=api_key_id, report_id=report_id
        )
        return Response({"access_uuid": str(access_uuid)})
