from types import SimpleNamespace

from django.test import SimpleTestCase
from openpyxl import Workbook

from dissemination.report_generation.excel.additional_ein_excel_sheet import (
    additional_ein_excel_sheet,
)
from dissemination.report_generation.excel.additional_uei_excel_sheet import (
    additional_uei_excel_sheet,
)
from dissemination.report_generation.excel.coversheets import (
    can_read_tribal_disclaimer,
    cannot_read_tribal_disclaimer,
    insert_dissemination_coversheet,
    limit_disclaimer,
)
from dissemination.report_generation.excel.utils import create_workbook
from dissemination.report_generation.findings_summary_report import (
    convert_bools,
    get_award,
    remove_default_sheet,
)


class ExcelSheetUtilityTests(SimpleTestCase):
    def test_additional_identifiers_generate_one_row_per_identifier(self):
        cases = (
            (additional_ein_excel_sheet, "additional_eins", ["123456789", "987654321"]),
            (
                additional_uei_excel_sheet,
                "additional_ueis",
                ["ABCDEFGHIJK1", "ABCDEFGHIJK2"],
            ),
        )
        for sheet, field, identifiers in cases:
            with self.subTest(sheet=sheet.sheet_name):
                audit = SimpleNamespace(
                    report_id="report-1", audit={field: identifiers}
                )
                self.assertEqual(
                    sheet.parse_audit_to_entries(audit),
                    [["report-1", identifier] for identifier in identifiers],
                )

    def test_additional_identifier_sheets_handle_missing_data(self):
        for sheet in (additional_ein_excel_sheet, additional_uei_excel_sheet):
            for audit in (
                None,
                SimpleNamespace(audit={}),
                SimpleNamespace(audit={"general": {}}),
            ):
                with self.subTest(sheet=sheet.sheet_name, audit=audit):
                    self.assertEqual(sheet.parse_audit_to_entries(audit), [[]])

    def test_workbook_contains_sorted_sheets_data_and_named_columns(self):
        data = {
            "zeta": {"field_names": ["report_id"], "entries": [["report-1"]]},
            "alpha": {"field_names": ["name"], "entries": [["A long name"]]},
        }
        workbook, _ = create_workbook(data)
        self.assertEqual(workbook.sheetnames, ["alpha", "zeta"])
        self.assertEqual(list(workbook["alpha"].values), [("name",), ("A long name",)])
        self.assertEqual(
            workbook.defined_names["alpha_name"].attr_text, "'alpha'!$A$2:$A$3"
        )
        self.assertGreaterEqual(
            workbook["alpha"].column_dimensions["A"].width, len("A long name")
        )
        self.assertFalse(workbook["alpha"].protection.sheet)

    def test_workbook_protects_sheets_when_requested(self):
        workbook, _ = create_workbook(
            {"sample": {"field_names": ["name"], "entries": []}},
            protect_sheets=True,
        )
        self.assertTrue(workbook["sample"].protection.sheet)
        self.assertTrue(workbook["sample"].protection.password)

    def test_dissemination_coversheet_displays_correct_tribal_disclaimer(self):
        cases = (
            (True, True, can_read_tribal_disclaimer),
            (True, False, cannot_read_tribal_disclaimer),
            (False, False, None),
        )
        for contains_tribal, include_private, expected in cases:
            with self.subTest(
                contains_tribal=contains_tribal, include_private=include_private
            ):
                workbook = Workbook()
                insert_dissemination_coversheet(
                    workbook, contains_tribal, include_private
                )
                self.assertEqual(workbook.sheetnames[0], "Coversheet")
                self.assertEqual(workbook["Coversheet"]["B2"].value, limit_disclaimer)
                self.assertEqual(workbook["Coversheet"]["B3"].value, expected)


class FindingsReportUtilityTests(SimpleTestCase):
    def test_look_up_award_by_report_and_reference(self):
        award = {"award_reference": "AWARD-0001"}
        awards = {("report-1", "AWARD-0001"): award}
        self.assertEqual(get_award(awards, "report-1", "AWARD-0001"), award)
        self.assertIsNone(get_award(awards, "report-2", "AWARD-0001"))

    def test_convert_bools_only_converts_recognized_values(self):
        values = ["Y", "TRUE", "T", "YES", "N", "NO", "FALSE", "F", "Other", None]
        result = convert_bools(dict(enumerate(values)))
        self.assertEqual(
            list(result.values()), [True] * 4 + [False] * 4 + ["Other", None]
        )

    def test_remove_default_sheet_is_safe_to_repeat(self):
        workbook = Workbook()
        workbook.create_sheet("Findings")
        remove_default_sheet(workbook)
        remove_default_sheet(workbook)
        self.assertEqual(workbook.sheetnames, ["Findings"])
