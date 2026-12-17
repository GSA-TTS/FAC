from datetime import timedelta
import logging
import os
import uuid

from django.conf import settings
from django.utils import timezone
import jwt
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from dissemination.models import OneTimeAccess, TribalApiAccessKeyIds

logger = logging.getLogger(__name__)

API_KEY_HEADER = "HTTP_X_API_USER_ID"
KEY_MAX_AGE = timedelta(days=180)


class RequestFileAccessView(APIView):
    """
    Django port of the PostgREST function formerly known as `api_vX.request_file_access(report_id)`.

    If the caller's API key (x-api-user-id header) is in TribalApiAccessKeyIds and
    was added within the last ~6 months, create a OneTimeAccess record and return
    its UUID. The UUID is redeemed via `OneTimeAccessDownloadView`.
    """

    authentication_classes = []
    permission_classes = []

    @staticmethod
    def _bearer_is_valid(request):
        """Validate the Bearer JWT against PGRST_JWT_SECRET."""
        auth = request.META.get("HTTP_AUTHORIZATION", "")
        parts = auth.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return False
        secret = os.environ.get("PGRST_JWT_SECRET")
        if not secret:
            return False
        try:
            jwt.decode(parts[1], secret, algorithms=["HS256"])
        except jwt.PyJWTError:
            return False
        return True

    def post(self, request):
        # Local: enforce the Bearer token. Online: auth left blank for now.
        # api.data.gov creates a JWT after validating the API key I THINK. So, we may be able to use this validation in the cloud environments as well.
        # if settings.ENVIRONMENT == "LOCAL" and not self._bearer_is_valid(request):
        if not self._bearer_is_valid(request):
            return Response(
                {"error": "Invalid or missing Bearer token"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        report_id = request.data.get("report_id")
        api_key_id = request.META.get(API_KEY_HEADER)

        if not report_id or not isinstance(report_id, str):
            return Response(
                {"error": "report_id is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Get the added date of the key from TribalApiAccessKeyIds, if it exists at all
        key_added = (
            TribalApiAccessKeyIds.objects.filter(key_id=api_key_id)
            .values_list("date_added", flat=True)
            .first()
            if api_key_id
            else None
        )
        # Check if the key is missing or too old (expired)
        cutoff = (timezone.now() - KEY_MAX_AGE).date()
        is_key_expired = key_added is not None and key_added < cutoff

        # Err if either the key is not on the list, or if it's expired.
        if key_added is None or is_key_expired:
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
