from types import SimpleNamespace
from unittest.mock import patch

from botocore.exceptions import ClientError
from django.conf import settings
from django.test import SimpleTestCase

from dissemination import remove_singleauditreport_pdf as pdf
from dissemination import remove_workbook_artifacts as workbook


class ArtifactCleanupHelperTests(SimpleTestCase):
    def setUp(self):
        self.audit = SimpleNamespace(report_id="report-1")
        self.keys = ["excel/one.xlsx", "excel/two.xlsx"]
        self.mapping = dict.fromkeys(self.keys, self.audit.report_id)

    @patch.object(workbook, "boto3_client")
    def test_bulk_delete_logs_success_and_failure(self, client):
        client.return_value.delete_objects.return_value = {
            "Deleted": [{"Key": self.keys[0]}, {}],
            "Errors": [{"Key": self.keys[1], "Message": "Denied"}, {}],
        }
        with patch.object(workbook.logger, "info") as info, patch.object(
            workbook.logger, "error"
        ) as error:
            workbook.delete_files_in_bulk(self.keys, self.audit.report_id)
            self.assertIn(self.keys[0], info.call_args.args[0])
            self.assertIn("Denied", error.call_args.args[0])
            info.assert_called_once()
            error.assert_called_once()
        client.return_value.delete_objects.assert_called_once_with(
            Bucket=settings.AWS_PRIVATE_STORAGE_BUCKET_NAME,
            Delete={"Objects": [{"Key": key} for key in self.keys]},
        )
        self.assertEqual(
            client.call_args.kwargs["endpoint_url"],
            settings.AWS_S3_PRIVATE_INTERNAL_ENDPOINT,
        )

    @patch.object(workbook, "boto3_client")
    def test_bulk_delete_no_errors(self, client):
        client.return_value.delete_objects.return_value = {
            "Deleted": [{"Key": self.keys[0]}]
        }
        with patch.object(workbook.logger, "error") as error:
            workbook.delete_files_in_bulk(self.keys[:1], self.audit.report_id)
            error.assert_not_called()

    @patch.object(workbook, "boto3_client")
    def test_bulk_delete_client_error_is_logged(self, client):
        client.return_value.delete_objects.side_effect = ClientError(
            {"Error": {"Code": "AccessDenied"}}, "DeleteObjects"
        )
        with patch.object(workbook.logger, "error") as error:
            workbook.delete_files_in_bulk(self.keys, self.audit.report_id)
            self.assertIn(self.audit.report_id, error.call_args.args[0])

    @patch.object(workbook, "boto3_client")
    def test_batch_removal_returns_report_ids_for_success_and_failure(self, client):
        client.return_value.delete_objects.return_value = {
            "Deleted": [{"Key": self.keys[0]}],
            "Errors": [{"Key": self.keys[1], "Message": "Denied"}],
        }
        success, failure = workbook.batch_removal(self.keys, [self.audit], self.mapping)
        self.assertEqual(
            success, [{"filename": self.keys[0], "sac_report_id": self.audit.report_id}]
        )
        self.assertEqual(
            failure,
            [
                {
                    "filename": self.keys[1],
                    "sac_report_id": self.audit.report_id,
                    "error_message": "Denied",
                }
            ],
        )

    @patch.object(workbook, "boto3_client")
    def test_batch_removal_accepts_empty_response_and_reports_exceptions(self, client):
        client.return_value.delete_objects.return_value = {}
        self.assertEqual(
            workbook.batch_removal([], [self.audit], self.mapping), ([], [])
        )
        for error in (
            ClientError({"Error": {"Code": "AccessDenied"}}, "DeleteObjects"),
            RuntimeError("unexpected"),
        ):
            with self.subTest(error=error):
                client.return_value.delete_objects.side_effect = error
                self.assertEqual(
                    workbook.batch_removal(self.keys, [self.audit], self.mapping),
                    ([], [{"error_message": str(error)}]),
                )

    def test_cleanup_for_audit_uses_correct_object_keys(self):
        for module, model, function, prefix, filename in (
            (
                workbook,
                workbook.ExcelFile,
                workbook.audit_remove_workbook_artifacts,
                "excel",
                "workbook.xlsx",
            ),
            (
                pdf,
                pdf.SingleAuditReportFile,
                pdf.audit_remove_singleauditreport_pdf,
                "singleauditreport",
                "report.pdf",
            ),
        ):
            with self.subTest(prefix=prefix):
                with patch.object(
                    model.objects,
                    "filter",
                    return_value=[SimpleNamespace(filename=filename)],
                ) as query, patch.object(module, "delete_files_in_bulk") as delete:
                    function(self.audit)
                    query.assert_called_once_with(audit=self.audit)
                    delete.assert_called_once_with(
                        [f"{prefix}/{filename}"], self.audit.report_id
                    )
                    delete.reset_mock()
                    query.return_value = []
                    function(self.audit)
                    delete.assert_not_called()

    def test_cleanup_handles_missing_files_and_query_errors(self):
        for module, model, function in (
            (workbook, workbook.ExcelFile, workbook.remove_workbook_artifacts),
            (workbook, workbook.ExcelFile, workbook.audit_remove_workbook_artifacts),
            (pdf, pdf.SingleAuditReportFile, pdf.remove_singleauditreport_pdf),
            (pdf, pdf.SingleAuditReportFile, pdf.audit_remove_singleauditreport_pdf),
        ):
            for error_type, log_method in (
                (model.DoesNotExist, "info"),
                (RuntimeError, "error"),
            ):
                with self.subTest(function=function.__name__, error=error_type):
                    with patch.object(
                        model.objects, "filter", side_effect=error_type
                    ), patch.object(module.logger, log_method) as log, patch.object(
                        module, "delete_files_in_bulk"
                    ) as delete:
                        function(self.audit)
                        delete.assert_not_called()
                        self.assertIn(self.audit.report_id, log.call_args.args[0])

    @patch.object(workbook, "batch_removal")
    @patch.object(workbook.ExcelFile.objects, "filter")
    def test_clean_artifacts_logs_failed_and_successful_deletes(self, query, remove):
        query.return_value = [SimpleNamespace(filename="one.xlsx", sac=self.audit)]
        remove.return_value = (
            [{"filename": self.keys[0]}],
            [{"filename": self.keys[1]}],
        )
        with patch.object(workbook.logger, "info") as info, patch.object(
            workbook.logger, "error"
        ) as error:
            workbook.clean_artifacts([self.audit])
            remove.assert_called_once_with(
                self.keys[:1], [self.audit], {self.keys[0]: self.audit.report_id}
            )
            self.assertIn("Successfully deleted", info.call_args.args[0])
            self.assertIn("Failed to delete", error.call_args.args[0])
            query.side_effect = RuntimeError("database error")
            workbook.clean_artifacts([self.audit])
            self.assertIn("database error", error.call_args.args[0])

    def test_invalid_partition_is_rejected(self):
        for partition in (0, 3):
            with self.subTest(partition=partition):
                with self.assertRaisesMessage(ValueError, "Invalid partition number"):
                    workbook.delete_workbooks(partition, 2)
