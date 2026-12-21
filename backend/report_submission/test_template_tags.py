from django.test import SimpleTestCase

from report_submission.templatetags.get_attr import get_attr
from report_submission.templatetags.space_before_striptags import space_before_striptags


class ReportSubmissionTemplateTagTests(SimpleTestCase):
    def test_get_attr_returns_value(self):
        self.assertEqual(get_attr({"field": "value"}, "field"), "value")

    def test_get_attr_returns_empty_string_for_missing_value(self):
        self.assertEqual(get_attr({}, "missing"), "")

    def test_space_before_striptags_preserves_spacing_between_errors(self):
        self.assertEqual(
            space_before_striptags(
                "<ul><li>An error.</li><li>Another error.</li></ul>"
            ),
            "An error. Another error.",
        )

    def test_space_before_striptags_handles_plain_text(self):
        self.assertEqual(space_before_striptags("  Error message  "), "Error message")
