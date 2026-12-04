import logging
import uuid as uuid_lib
from datetime import timedelta

from django.utils import timezone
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

    def post(self, request):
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
        # Check if the key is older than 6 months, and therefore expired
        cutoff = (timezone.now() - KEY_MAX_AGE).date()
        is_key_expired = key_added < cutoff

        # Err if either the key is not on the list, or if it's expired.
        if key_added is None or is_key_expired:
            return Response(
                {"error": "Unauthorized access or key older than 6 months"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Equivalent to Postgres' gen_random_uuid()
        access_uuid = uuid_lib.uuid4()
        OneTimeAccess.objects.create(
            uuid=access_uuid, api_key_id=api_key_id, report_id=report_id
        )
        return Response({"access_uuid": str(access_uuid)})
