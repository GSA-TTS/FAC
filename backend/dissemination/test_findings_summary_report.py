from unittest.mock import patch

from django.test import SimpleTestCase
from openpyxl import load_workbook

from dissemination.models import FederalAward, Finding, General
from dissemination.report_generation.findings_summary_report import (
    generate_findings_summary_report,
)


class FindingsSummaryReportTests(SimpleTestCase):
    @patch.object(General.objects, "filter")
    @patch.object(FederalAward.objects, "filter")
    @patch.object(Finding.objects, "filter")
    def test_workbook_groups_sorts_and_deduplicates_findings(
        self, findings, awards, general
    ):
        gsa_id = "2024-06-GSAFAC-0000000001"
        census_id = "2023-06-CENSUS-0000000002"
        general.return_value = [
            General(
                report_id=gsa_id,
                auditee_name="Example A",
                auditee_uei="ABCDEFGHIJK1",
                cognizant_agency="84",
            ),
            General(
                report_id=census_id,
                auditee_name="Example B",
                auditee_uei="ABCDEFGHIJK2",
                oversight_agency="93",
            ),
        ]

        def award(report_id, reference, agency):
            return FederalAward(
                report_id_id=report_id,
                award_reference=reference,
                federal_agency_prefix=agency,
                federal_award_extension="123",
                federal_program_name="Example program",
                amount_expended=1000,
                is_direct="Y",
                is_major="N",
                is_passthrough_award="N",
                passthrough_amount=0,
            )

        def finding(report_id, award_reference, reference_number):
            return Finding(
                report_id_id=report_id,
                award_reference=award_reference,
                reference_number=reference_number,
                is_modified_opinion="N",
                is_other_matters="N",
                is_material_weakness="Y",
                is_significant_deficiency="N",
                is_other_findings="N",
                is_questioned_costs="Y",
                is_repeat_finding="N",
            )

        awards.return_value = [
            award(gsa_id, "AWARD-1", "84"),
            award(census_id, "AWARD-1", "93"),
        ]
        first = finding(gsa_id, "AWARD-1", "2024-001")
        findings.return_value = [
            finding(gsa_id, "AWARD-1", "2024-002"),
            first,
            first,
            finding(gsa_id, "UNMATCHED", "2024-003"),
            finding(census_id, "AWARD-1", "2023-001"),
        ]
        report_ids = [gsa_id, census_id, "report-without-findings"]

        filename, data = generate_findings_summary_report(report_ids)
        self.assertRegex(filename, r"^findings-summary-\d{14}\.xlsx$")
        workbook = load_workbook(data)
        self.addCleanup(workbook.close)
        self.assertEqual(workbook.sheetnames, ["84", "93"])
        sheet = workbook["84"]
        self.assertEqual(sheet.max_row, 3)
        self.assertEqual(sheet["E2"].value, "2024-001")
        self.assertEqual(sheet["E3"].value, "2024-002")
        self.assertEqual(sheet["F2"].value, "84.123")
        self.assertEqual(sheet["G2"].value, "COG")
        self.assertEqual(sheet["H2"].value, "84")
        self.assertEqual(sheet["J2"].value, 1000)
        self.assertEqual(sheet["K2"].value, "YES")
        self.assertEqual(sheet["L2"].value, "NO")
        self.assertEqual(sheet["Q2"].value, "YES")
        self.assertEqual(sheet["Q2"].fill.patternType, "solid")
        self.assertIsNone(sheet["L2"].fill.patternType)
        self.assertEqual(
            sheet["A2"].hyperlink.target,
            f"https://app.fac.gov/dissemination/report/pdf/{gsa_id}",
        )
        self.assertEqual(
            sheet["B2"].hyperlink.target,
            f"https://app.fac.gov/dissemination/summary/{gsa_id}",
        )
        oversight = workbook["93"]
        self.assertEqual(oversight.max_row, 2)
        self.assertEqual(oversight["A2"].value, census_id)
        self.assertEqual(oversight["G2"].value, "OVER")
        self.assertEqual(oversight["H2"].value, "93")
        findings.assert_called_once_with(report_id__in=report_ids)
        awards.assert_called_once_with(
            report_id__in={gsa_id, census_id}, findings_count__gte=1
        )
        general.assert_called_once_with(report_id__in={gsa_id, census_id})
