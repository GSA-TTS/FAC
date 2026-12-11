from django.test import TestCase
from model_bakery import baker
from openpyxl import load_workbook

from dissemination.models import FederalAward, Finding, General
from dissemination.report_generation.findings_summary_report import (
    generate_findings_summary_report,
)


class FindingsSummaryReportTests(TestCase):
    def test_workbook_groups_sorts_and_deduplicates_findings(self):
        gsa_id = "2024-06-GSAFAC-0000000001"
        census_id = "2023-06-CENSUS-0000000002"
        gsa = baker.make(
            General,
            report_id=gsa_id,
            auditee_name="Example A",
            auditee_uei="ABCDEFGHIJK1",
            cognizant_agency="84",
            oversight_agency="",
        )
        census = baker.make(
            General,
            report_id=census_id,
            auditee_name="Example B",
            auditee_uei="ABCDEFGHIJK2",
            cognizant_agency="",
            oversight_agency="93",
        )
        without_findings = baker.make(General, report_id="2024-06-GSAFAC-0000000003")
        excluded = baker.make(General, report_id="2024-06-GSAFAC-0000000004")

        def award(report, reference, agency, findings_count=1):
            return baker.make(
                FederalAward,
                report_id=report,
                award_reference=reference,
                federal_agency_prefix=agency,
                federal_award_extension="123",
                federal_program_name="Example program",
                amount_expended=1000,
                findings_count=findings_count,
                is_direct="Y",
                is_major="N",
                is_passthrough_award="N",
                passthrough_amount=0,
            )

        def finding(report, award_reference, reference_number, **kwargs):
            return baker.make(
                Finding,
                report_id=report,
                award_reference=award_reference,
                reference_number=reference_number,
                is_modified_opinion="N",
                is_other_matters="N",
                is_material_weakness="Y",
                is_significant_deficiency="N",
                is_other_findings="N",
                is_questioned_costs="Y",
                is_repeat_finding="N",
                prior_finding_ref_numbers="",
                **kwargs,
            )

        award(gsa, "AWARD-1", "84", findings_count=2)
        award(census, "AWARD-1", "93")
        award(gsa, "ZERO-FINDINGS", "84", findings_count=0)
        award(excluded, "AWARD-1", "84")
        finding(gsa, "AWARD-1", "2024-002")
        # Multiple compliance requirements for the same finding produce one row.
        finding(gsa, "AWARD-1", "2024-001", type_requirement="A")
        finding(gsa, "AWARD-1", "2024-001", type_requirement="B")
        finding(gsa, "UNMATCHED", "2024-003")
        finding(gsa, "ZERO-FINDINGS", "2024-004")
        finding(census, "AWARD-1", "2023-001")
        finding(excluded, "AWARD-1", "2024-005")
        report_ids = [gsa_id, census_id, without_findings.report_id]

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
