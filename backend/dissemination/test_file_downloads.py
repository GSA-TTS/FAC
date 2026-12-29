from datetime import datetime, timezone
from unittest.mock import ANY, patch

from django.conf import settings
from django.http import Http404
from django.test import TestCase

from audit.fixtures.excel import FORM_SECTIONS
from audit.models import (
    ExcelFile,
    generate_sac_report_id,
    SingleAuditChecklist,
    SingleAuditReportFile,
)
from audit.models.constants import SAC_SEQUENCE_ID
from audit.models.utils import get_next_sequence_id
from dissemination.file_downloads import get_filename

from model_bakery import baker


class PrivateS3DownloadCredentialTests(TestCase):
    @patch("dissemination.file_downloads.boto3_client")
    def test_file_exists_uses_read_credentials(self, boto3_client):
        from dissemination.file_downloads import file_exists

        client = boto3_client.return_value

        with self.settings(
            AWS_PRIVATE_READ_REGION_NAME="read-region",
            AWS_PRIVATE_READ_ACCESS_KEY_ID="read-key",
            AWS_PRIVATE_READ_SECRET_ACCESS_KEY="read-secret",
            AWS_PRIVATE_READ_INTERNAL_ENDPOINT="https://read.internal",
            AWS_PRIVATE_READ_STORAGE_BUCKET_NAME="read-bucket",
        ):
            self.assertTrue(file_exists("singleauditreport/report.pdf"))

        boto3_client.assert_called_once_with(
            service_name="s3",
            region_name="read-region",
            aws_access_key_id="read-key",
            aws_secret_access_key="read-secret",
            endpoint_url="https://read.internal",
            config=ANY,
        )
        client.head_object.assert_called_once_with(
            Bucket="read-bucket",
            Key="singleauditreport/report.pdf",
        )

    @patch("dissemination.file_downloads.file_exists", return_value=True)
    @patch("dissemination.file_downloads.boto3_client")
    def test_get_download_url_uses_read_credentials(
        self, boto3_client, _file_exists
    ):
        from dissemination.file_downloads import get_download_url

        client = boto3_client.return_value
        client.generate_presigned_url.return_value = "https://download.example"

        with self.settings(
            AWS_PRIVATE_READ_REGION_NAME="read-region",
            AWS_PRIVATE_READ_ACCESS_KEY_ID="read-key",
            AWS_PRIVATE_READ_SECRET_ACCESS_KEY="read-secret",
            AWS_PRIVATE_READ_EXTERNAL_ENDPOINT="https://read.external",
            AWS_PRIVATE_READ_STORAGE_BUCKET_NAME="read-bucket",
        ):
            url = get_download_url("singleauditreport/report.pdf")

        self.assertEqual(url, "https://download.example")
        boto3_client.assert_called_once_with(
            service_name="s3",
            region_name="read-region",
            aws_access_key_id="read-key",
            aws_secret_access_key="read-secret",
            endpoint_url="https://read.external",
            config=ANY,
        )
        client.generate_presigned_url.assert_called_once_with(
            ClientMethod="get_object",
            Params={
                "Bucket": "read-bucket",
                "Key": "singleauditreport/report.pdf",
                "ResponseContentDisposition": "attachment;filename=report.pdf",
            },
            ExpiresIn=30,
        )


class GetFilenameTests(TestCase):
    def setUp(self):
        pass

    def _report_id(self, sequence, source):
        today = datetime.now(timezone.utc).date().isoformat()
        return generate_sac_report_id(sequence=sequence, end_date=today, source=source)

    def test_gsafac_no_singleauditchecklist(self):
        """
        Given a report ID associated with a GSAFAC sourced SAC, for which there is no SingleAuditChecklist
        When get_filename is called for that report ID
        Then get_filename should throw an Http404 error
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        self.assertRaises(Http404, get_filename, report_id, "report")

        for form_section in FORM_SECTIONS:
            self.assertRaises(Http404, get_filename, report_id, form_section)

    def test_gsafac_no_singleauditreportfile(self):
        """
        Given a report ID associated with a GSAFAC sourced SAC, for which there is no SingleAuditReportFile
        When get_filename is called for that report ID
        Then get_filename should throw an Http404 error
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)

        self.assertRaises(Http404, get_filename, report_id, "report")

    def test_gsafac_with_singleauditreportfile(self):
        """
        Given a report ID associated with a GSAFAC sourced SAC, for which there is a SingleAuditReportFile
        When get_filename is called for that report ID
        Then get_filename should return a valid filename
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        sac = baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)
        baker.make(SingleAuditReportFile, sac=sac)

        filename = get_filename(report_id, "report")

        self.assertEqual(f"singleauditreport/{report_id}.pdf", filename)

    def test_gsafac_no_excelfile(self):
        """
        Given a report ID associated with a GSAFAC sourced SAC, for which there is no ExcelFile
        When get_filename is called for that report ID
        Then get_filename should throw an Http404 error
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)

        for form_section in FORM_SECTIONS:
            self.assertRaises(Http404, get_filename, report_id, form_section)

    def test_gsafac_with_excelfile(self):
        """
        Given a report ID associated with a GSAFAC sourced SAC, for which there is an ExcelFile
        When get_filename is called for that report ID
        Then get_filename should return a valid filename
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        sac = baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)

        for form_section in FORM_SECTIONS:
            baker.make(ExcelFile, sac=sac, form_section=form_section)

            filename = get_filename(report_id, form_section)
            self.assertEqual(f"excel/{report_id}--{form_section}.xlsx", filename)

    def test_census_no_singleauditchecklist(self):
        """
        Given a report ID associated with a CENSUS sourced SAC, for which there is no SingleAuditChecklist
        When get_filename is called for that report ID
        Then get_filename should return a valid filename
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, settings.CENSUS_DATA_SOURCE)

        filename = get_filename(report_id, "report")

        self.assertEqual(f"singleauditreport/{report_id}.pdf", filename)

    def test_census_no_singleauditreportfile(self):
        """
        Given a report ID associated with a CENSUS sourced SAC, for which there is no SingleAuditReportFile
        When get_filename is called for that report ID
        Then get_filename should return a valid
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, "GSAFAC")

        baker.make(SingleAuditChecklist, report_id=report_id)

        self.assertRaises(Http404, get_filename, report_id, "report")

    def test_census_with_singleauditreportfile(self):
        """
        Given a report ID associated with a CENSUS sourced SAC, for which there is a SingleAuditReportFile
        When get_filename is called for that report ID
        Then get_filename should return a valid filename
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, settings.CENSUS_DATA_SOURCE)

        sac = baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)
        baker.make(SingleAuditReportFile, sac=sac)

        filename = get_filename(report_id, "report")

        self.assertEqual(f"singleauditreport/{report_id}.pdf", filename)

    def test_census_no_excelfile(self):
        """
        Given a report ID associated with a CENSUS sourced SAC, for which there is no ExcelFile
        When get_filename is called for that report ID
        Then get_filename should throw an Http404 error
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, settings.CENSUS_DATA_SOURCE)

        baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)

        for form_section in FORM_SECTIONS:
            self.assertRaises(Http404, get_filename, report_id, form_section)

    def test_census_with_excelfile(self):
        """
        Given a report ID associated with a CENSUS sourced SAC, for which there is an ExcelFile
        When get_filename is called for that report ID
        Then get_filename should return a valid filename
        """
        sequence = get_next_sequence_id(SAC_SEQUENCE_ID)
        report_id = self._report_id(sequence, settings.CENSUS_DATA_SOURCE)

        sac = baker.make(SingleAuditChecklist, id=sequence, report_id=report_id)

        for form_section in FORM_SECTIONS:
            baker.make(ExcelFile, sac=sac, form_section=form_section)

            filename = get_filename(report_id, form_section)
            self.assertEqual(f"excel/{report_id}--{form_section}.xlsx", filename)
