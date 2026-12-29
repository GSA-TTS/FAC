import logging

from django.conf import settings
from django.http import Http404

from boto3 import client as boto3_client
from botocore.client import ClientError, Config

from audit.models import ExcelFile, SingleAuditReportFile, SingleAuditChecklist, Audit
from audit.models.constants import STATUS

logger = logging.getLogger(__name__)


# TODO: Update Post SOC Launch -> replace get_filename with get_filename_from_audit.
def get_filename(report_id, file_type):
    # .first() returns None if nothing is there.
    sac = SingleAuditChecklist.objects.filter(report_id=report_id).first()
    if file_type == "report":
        try:
            if sac:
                file_obj = SingleAuditReportFile.objects.filter(sac=sac).latest(
                    "date_created"
                )
                return f"singleauditreport/{file_obj.filename}"
            else:
                if settings.CENSUS_DATA_SOURCE in report_id:
                    return f"singleauditreport/{report_id}.pdf"
                else:
                    raise Http404()
        except SingleAuditReportFile.DoesNotExist:
            raise Http404()
    else:
        try:
            file_obj = ExcelFile.objects.filter(sac=sac, form_section=file_type).latest(
                "date_created"
            )
            return f"excel/{file_obj.filename}"
        except ExcelFile.DoesNotExist:
            raise Http404()


def get_filename_from_audit(report_id, file_type):
    """
    Basically a copy of above. Used for "SOT Beta" pages. Post launch this method should replace get_filename above.
    """
    audit = Audit.objects.filter(
        report_id=report_id, submission_status=STATUS.DISSEMINATED
    ).first()
    if file_type == "report":
        try:
            if audit:
                file_obj = SingleAuditReportFile.objects.filter(audit=audit).latest(
                    "date_created"
                )
                return f"singleauditreport/{file_obj.filename}"
            else:
                if settings.CENSUS_DATA_SOURCE in report_id:
                    return f"singleauditreport/{report_id}.pdf"
                else:
                    raise Http404()
        except SingleAuditReportFile.DoesNotExist:
            raise Http404()
    else:
        try:
            file_obj = ExcelFile.objects.filter(
                audit=audit, form_section=file_type
            ).latest("date_created")
            return f"excel/{file_obj.filename}"
        except ExcelFile.DoesNotExist:
            raise Http404()


def file_exists(filename, show_warning=True):
    # this client uses the internal endpoint url because we're making a request to S3 from within the app
    s3_client = boto3_client(
        service_name="s3",
        region_name=settings.AWS_PRIVATE_READ_REGION_NAME,
        aws_access_key_id=settings.AWS_PRIVATE_READ_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_PRIVATE_READ_SECRET_ACCESS_KEY,
        endpoint_url=settings.AWS_PRIVATE_READ_INTERNAL_ENDPOINT,
        config=Config(signature_version="s3v4"),
    )

    try:
        s3_client.head_object(
            Bucket=settings.AWS_PRIVATE_READ_STORAGE_BUCKET_NAME,
            Key=filename,
        )

        return True
    except ClientError:
        if show_warning:
            logger.warning(f"Unable to locate file {filename} in S3!")
        return False


def get_download_url(filename):
    try:
        # this client uses the external endpoint url because we're generating a request URL that is eventually triggered from outside the app
        s3_client = boto3_client(
            service_name="s3",
            region_name=settings.AWS_PRIVATE_READ_REGION_NAME,
            aws_access_key_id=settings.AWS_PRIVATE_READ_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_PRIVATE_READ_SECRET_ACCESS_KEY,
            endpoint_url=settings.AWS_PRIVATE_READ_EXTERNAL_ENDPOINT,
            config=Config(signature_version="s3v4"),
        )

        if file_exists(filename):
            # Remove directory information
            nicer_filename = filename.split("/")[-1]
            response = s3_client.generate_presigned_url(
                ClientMethod="get_object",
                Params={
                    "Bucket": settings.AWS_PRIVATE_READ_STORAGE_BUCKET_NAME,
                    "Key": filename,
                    "ResponseContentDisposition": f"attachment;filename={nicer_filename}",
                },
                ExpiresIn=30,
            )

            return response
        else:
            raise Http404("File not found")
    except ClientError:
        raise Http404("File not found")


def copy_file(source_key, dest_key):
    """
    Copy a file within the private S3 bucket from source_key to dest_key.
    Returns True on success, raises Http404 if the source does not exist.
    """
    if not file_exists(source_key):
        raise Http404(f"Unable to locate file {source_key} in S3!")

    s3_client = boto3_client(
        service_name="s3",
        region_name=settings.AWS_S3_PRIVATE_REGION_NAME,
        aws_access_key_id=settings.AWS_PRIVATE_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_PRIVATE_SECRET_ACCESS_KEY,
        endpoint_url=settings.AWS_S3_PRIVATE_INTERNAL_ENDPOINT,
        config=Config(signature_version="s3v4"),
    )

    source_bucket = settings.AWS_PRIVATE_STORAGE_BUCKET_NAME
    try:
        s3_client.copy_object(
            Bucket=source_bucket,
            Key=dest_key,
            CopySource={"Bucket": source_bucket, "Key": source_key},
        )
        return True
    except ClientError as err:
        logger.error(f"Failed to copy S3 object {source_key} -> {dest_key}: {err}")
        raise Http404("Failed to copy file") from err
