from unittest.mock import patch

from botocore.exceptions import ClientError
from django.conf import settings
from django.http import Http404
from django.test import SimpleTestCase

from dissemination import file_downloads


class FileDownloadHelperTests(SimpleTestCase):
    filename = "excel/report.xlsx"

    def setUp(self):
        client_patch = patch("dissemination.file_downloads.boto3_client")
        self.client_factory = client_patch.start()
        self.addCleanup(client_patch.stop)
        self.client = self.client_factory.return_value

    def test_file_exists_checks_private_bucket(self):
        self.assertTrue(file_downloads.file_exists(self.filename))
        self.client.head_object.assert_called_once_with(
            Bucket=settings.AWS_PRIVATE_STORAGE_BUCKET_NAME, Key=self.filename
        )
        self.assertEqual(
            self.client_factory.call_args.kwargs["endpoint_url"],
            settings.AWS_S3_PRIVATE_INTERNAL_ENDPOINT,
        )

    def test_missing_file_can_suppress_warning(self):
        self.client.head_object.side_effect = ClientError(
            {"Error": {"Code": "404"}}, "HeadObject"
        )
        with patch.object(file_downloads.logger, "warning") as warning:
            self.assertFalse(file_downloads.file_exists(self.filename))
            warning.assert_called_once()
            warning.reset_mock()
            self.assertFalse(
                file_downloads.file_exists(self.filename, show_warning=False)
            )
            warning.assert_not_called()

    @patch("dissemination.file_downloads.file_exists", return_value=True)
    def test_download_url_uses_external_endpoint_and_attachment_name(self, exists):
        self.client.generate_presigned_url.return_value = "https://example.org/download"
        self.assertEqual(
            file_downloads.get_download_url(self.filename),
            "https://example.org/download",
        )
        exists.assert_called_once_with(self.filename)
        self.assertEqual(
            self.client_factory.call_args.kwargs["endpoint_url"],
            settings.AWS_S3_PRIVATE_EXTERNAL_ENDPOINT,
        )
        self.client.generate_presigned_url.assert_called_once_with(
            ClientMethod="get_object",
            Params={
                "Bucket": settings.AWS_PRIVATE_STORAGE_BUCKET_NAME,
                "Key": self.filename,
                "ResponseContentDisposition": "attachment;filename=report.xlsx",
            },
            ExpiresIn=30,
        )

    @patch("dissemination.file_downloads.file_exists", return_value=False)
    def test_missing_file_does_not_generate_url(self, exists):
        with self.assertRaisesMessage(Http404, "File not found"):
            file_downloads.get_download_url(self.filename)
        exists.assert_called_once_with(self.filename)
        self.client.generate_presigned_url.assert_not_called()

    @patch("dissemination.file_downloads.file_exists", return_value=True)
    def test_download_url_translates_client_error(self, exists):
        self.client.generate_presigned_url.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "GetObject"
        )
        with self.assertRaisesMessage(Http404, "File not found"):
            file_downloads.get_download_url(self.filename)

    @patch("dissemination.file_downloads.file_exists", return_value=True)
    def test_copy_file_uses_private_bucket(self, exists):
        destination = "excel/copy.xlsx"
        self.assertTrue(file_downloads.copy_file(self.filename, destination))
        exists.assert_called_once_with(self.filename)
        bucket = settings.AWS_PRIVATE_STORAGE_BUCKET_NAME
        self.client.copy_object.assert_called_once_with(
            Bucket=bucket,
            Key=destination,
            CopySource={"Bucket": bucket, "Key": self.filename},
        )

    @patch("dissemination.file_downloads.file_exists", return_value=False)
    def test_copy_missing_source_is_rejected(self, exists):
        with self.assertRaisesMessage(Http404, self.filename):
            file_downloads.copy_file(self.filename, "excel/copy.xlsx")
        self.client_factory.assert_not_called()

    @patch("dissemination.file_downloads.file_exists", return_value=True)
    def test_copy_file_translates_client_error(self, exists):
        self.client.copy_object.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "CopyObject"
        )
        with patch.object(file_downloads.logger, "error") as error:
            with self.assertRaisesMessage(Http404, "Failed to copy file"):
                file_downloads.copy_file(self.filename, "excel/copy.xlsx")
            error.assert_called_once()


class AuditFilenameTests(SimpleTestCase):
    def setUp(self):
        for model in (
            file_downloads.Audit,
            file_downloads.SingleAuditReportFile,
            file_downloads.ExcelFile,
        ):
            model_patch = patch.object(model.objects, "filter")
            mock_filter = model_patch.start()
            self.addCleanup(model_patch.stop)
            setattr(self, model.__name__, mock_filter)

    def test_get_report_uses_latest_file_from_disseminated_audit(self):
        audit = self.Audit.return_value.first.return_value
        self.SingleAuditReportFile.return_value.latest.return_value.filename = (
            "latest.pdf"
        )
        self.assertEqual(
            file_downloads.get_filename_from_audit("GSAFAC-123", "report"),
            "singleauditreport/latest.pdf",
        )
        self.Audit.assert_called_once_with(
            report_id="GSAFAC-123",
            submission_status=file_downloads.STATUS.DISSEMINATED,
        )
        self.SingleAuditReportFile.assert_called_once_with(audit=audit)
        self.SingleAuditReportFile.return_value.latest.assert_called_once_with(
            "date_created"
        )

    def test_get_excel_uses_requested_section(self):
        audit = self.Audit.return_value.first.return_value
        self.ExcelFile.return_value.latest.return_value.filename = "latest.xlsx"
        self.assertEqual(
            file_downloads.get_filename_from_audit("GSAFAC-123", "federal_awards"),
            "excel/latest.xlsx",
        )
        self.ExcelFile.assert_called_once_with(
            audit=audit, form_section="federal_awards"
        )
        self.ExcelFile.return_value.latest.assert_called_once_with("date_created")

    def test_missing_audit_only_falls_back_for_census_report(self):
        self.Audit.return_value.first.return_value = None
        census_id = f"{settings.CENSUS_DATA_SOURCE}-123"
        self.assertEqual(
            file_downloads.get_filename_from_audit(census_id, "report"),
            f"singleauditreport/{census_id}.pdf",
        )
        with self.assertRaises(Http404):
            file_downloads.get_filename_from_audit("GSAFAC-123", "report")

    def test_missing_upload_raises_404(self):
        cases = (
            (
                "report",
                self.SingleAuditReportFile,
                file_downloads.SingleAuditReportFile.DoesNotExist,
            ),
            ("federal_awards", self.ExcelFile, file_downloads.ExcelFile.DoesNotExist),
        )
        for section, mock_filter, error in cases:
            with self.subTest(section=section):
                mock_filter.return_value.latest.side_effect = error
                with self.assertRaises(Http404):
                    file_downloads.get_filename_from_audit("GSAFAC-123", section)
