from django.test import SimpleTestCase

from audit.models.constants import HHS_AGENCY_NUMBER
from audit.intakelib.checks.check_aln_extensions import check_aln_extensions


class TestCheckAlnExtensions(SimpleTestCase):
    def setUp(self):
        self.ir = [
            {
                "name": "Form",
                "ranges": [
                    {
                        "end_cell": {"column": "B", "row": "2"},
                        "name": "federal_agency_prefix",
                        "start_cell": {"column": "B", "row": "2"},
                        "values": ["99"],
                    },
                ],
            },
            {
                "name": "Form",
                "ranges": [
                    {
                        "end_cell": {"column": "C", "row": "2"},
                        "name": "three_digit_extension",
                        "start_cell": {"column": "C", "row": "2"},
                        "values": ["123"],
                    },
                ],
            },
        ]

    def test_check_aln_extension_standard(self):
        """Valid extension passes"""
        result = check_aln_extensions(self.ir)
        self.assertEqual(len(result), 0)

    def test_check_aln_extension_hhs_letters(self):
        """3 letters passes with HHS prefix"""
        self.ir[0]["ranges"][0]["values"] = [HHS_AGENCY_NUMBER]
        self.ir[1]["ranges"][0]["values"] = ["XYZ"]
        result = check_aln_extensions(self.ir)
        self.assertEqual(len(result), 0)

    def test_check_aln_extension_hhs_numbers(self):
        """3 numbers passes with HHS prefix"""
        self.ir[0]["ranges"][0]["values"] = [HHS_AGENCY_NUMBER]
        result = check_aln_extensions(self.ir)
        self.assertEqual(len(result), 0)

    def test_check_aln_extension_invalid_length(self):
        """Invalid length fails"""
        self.ir[1]["ranges"][0]["values"] = ["1"]  # Invalid length
        result = check_aln_extensions(self.ir)
        self.assertEqual(len(result), 1)

    def test_check_aln_extension_invalid_chars(self):
        """3 letters fails when not HHS prefix"""
        self.ir[1]["ranges"][0]["values"] = ["XYZ"]  # Invalid chars
        result = check_aln_extensions(self.ir)
        self.assertEqual(len(result), 1)
