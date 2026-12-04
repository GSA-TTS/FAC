from django.test import SimpleTestCase
from django.core.exceptions import ValidationError

from backend.audit.intakelib.checks.check_aln_prefixes import check_aln_prefixes


class TestCheckAlnPrefixes(SimpleTestCase):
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
        ]

    def test_check_aln_prefix_standard(self):
        """Standard prefix should raise no error"""
        check_aln_prefixes(self.ir)

    def test_check_aln_prefix_invalid_length(self):
        """Invalid length should raise an error"""
        self.ir[0]["ranges"][0]["values"] = ["999"]  # Invalid length

        with self.assertRaises(ValidationError):
            check_aln_prefixes(self.ir)

    def test_check_aln_prefix_invalid_chars(self):
        """Invalid characters should raise an error"""
        self.ir[0]["ranges"][0]["values"] = ["AB"]  # Invalid chars

        with self.assertRaises(ValidationError):
            check_aln_prefixes(self.ir)
