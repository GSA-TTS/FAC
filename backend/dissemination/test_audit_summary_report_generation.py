from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from openpyxl import load_workbook

from dissemination.report_generation import audit_summary_reports as reports
from dissemination.report_generation.excel.coversheets import (
    can_read_tribal_disclaimer,
    cannot_read_tribal_disclaimer,
    note_coversheet_excel_sheet,
)
from dissemination.report_generation.excel.utils import REPORT_FORMAT


class AuditSummaryReportGenerationTests(SimpleTestCase):
    def setUp(self):
        self.report_id = "2024-06-GSAFAC-0000000001"
        self.audit = SimpleNamespace(
            report_id=self.report_id,
            audit={
                "additional_eins": ["123456789"],
                "additional_ueis": ["GNU9RNVE6J68"],
                "federal_awards": {
                    "awards": [
                        {
                            "award_reference": "AWARD-1",
                            "program": {
                                "federal_agency_prefix": "84",
                                "three_digit_extension": "123",
                                "program_name": "Program A",
                                "number_of_audit_findings": 1,
                                "amount_expended": 1000,
                            },
                            "cluster": {},
                            "direct_or_indirect_award": {"is_direct": "Y"},
                        }
                    ]
                },
                "passthrough": [
                    {
                        "award_reference": "AWARD-1",
                        "passthrough_name": "Example agency",
                        "passthrough_id": "P-1",
                    }
                ],
                "corrective_action_plan": [
                    {
                        "reference_number": "2024-001",
                        "planned_action": "Corrective action",
                        "contains_chart_or_table": False,
                    }
                ],
                "findings_text": [
                    {
                        "reference_number": "2024-001",
                        "finding_text": "Finding detail",
                        "contains_chart_or_table": False,
                    }
                ],
                "notes_to_sefa": {
                    "accounting_policies": "Accounting policy",
                    "rate_explained": "Rate explanation",
                    "is_minimis_rate_used": "N",
                },
            },
        )

    @patch.object(reports.Audit.objects, "filter")
    def test_workbook_contains_report_data_and_enforces_restricted_sheets(self, query):
        for include_private, disclaimer in (
            (False, cannot_read_tribal_disclaimer),
            (True, can_read_tribal_disclaimer),
        ):
            with self.subTest(include_private=include_private):
                query.reset_mock()
                query.side_effect = [[self.audit], SimpleNamespace(count=lambda: 1)]
                filename, data = reports.generate_audit_summary_report(
                    [self.report_id, self.report_id], include_private=include_private
                )
                self.assertRegex(filename, r"^audit-fac-summary-report-\d{14}\.xlsx$")
                workbook = load_workbook(data)
                self.addCleanup(workbook.close)
                self.assertEqual(workbook.sheetnames[0], "Coversheet")
                self.assertEqual(workbook["Coversheet"]["B3"].value, disclaimer)
                self.assertEqual(workbook["additionalein"]["B2"].value, "123456789")
                self.assertEqual(workbook["federalaward"]["E2"].value, "84.123")
                self.assertEqual(workbook["federalaward"]["I2"].value, 1000)
                self.assertEqual(workbook["passthrough"]["C2"].value, "Example agency")
                self.assertEqual(
                    workbook["captext"]["C2"].value,
                    "Corrective action" if include_private else None,
                )
                self.assertEqual(
                    workbook["findingtext"]["E2"].value,
                    "Finding detail" if include_private else None,
                )
                self.assertEqual(
                    query.call_args_list[0].kwargs, {"report_id__in": {self.report_id}}
                )
                self.assertEqual(
                    query.call_args_list[1].kwargs,
                    {
                        "report_id__in": [self.report_id, self.report_id],
                        "organization_type": reports.ORGANIZATION_TYPE.TRIBAL,
                        "is_public": False,
                    },
                )

    @patch.object(reports.Audit.objects, "filter")
    def test_pre_submission_report_has_protected_review_coversheet(self, query):
        query.return_value = [self.audit]
        _, data = reports.generate_audit_summary_report(
            [self.report_id], pre_submission=True
        )
        workbook = load_workbook(data)
        self.addCleanup(workbook.close)
        cover = workbook["Coversheet"]
        self.assertTrue(cover.protection.sheet)
        self.assertIn("review only", cover["B2"].value)
        query.assert_called_once_with(report_id__in={self.report_id})

    @patch.object(reports.Audit.objects, "filter")
    def test_public_workbook_without_private_tribal_records(self, query):
        query.side_effect = [[], SimpleNamespace(count=lambda: 0)]
        _, data = reports.generate_audit_summary_report([self.report_id])
        workbook = load_workbook(data)
        self.addCleanup(workbook.close)
        self.assertIsNone(workbook["Coversheet"]["B3"].value)
        self.assertEqual(
            list(workbook["additionalein"].values), [("report_id", "additional_ein")]
        )

    def test_empty_audit_or_missing_sections_are_safe(self):
        for mapping in REPORT_FORMAT:
            for audit in (
                None,
                SimpleNamespace(audit={}),
                SimpleNamespace(audit={"general": {}}),
            ):
                with self.subTest(sheet=mapping.sheet_name, audit=audit):
                    self.assertEqual(mapping.parse_audit_to_entries(audit), [[]])

    def test_note_coversheet_extracts_accounting_policy(self):
        self.assertEqual(
            note_coversheet_excel_sheet.parse_audit_to_entries(self.audit),
            [[self.report_id, "Accounting policy", "Rate explanation", "N"]],
        )
