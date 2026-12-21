from django.test import SimpleTestCase

from audit.models.constants import RESUBMISSION_STATUS, RESUBMISSION_TYPE
from dissemination.templatetags.getkey import getkey
from dissemination.templatetags.resubmission_status_presentation import (
    resubmission_status_presentation,
)
from dissemination.templatetags.resubmission_type_presentation import (
    resubmission_type_presentation,
)


class DisseminationTemplateTagTests(SimpleTestCase):
    def test_getkey_returns_value_for_key_with_spaces(self):
        self.assertEqual(getkey({"Notes to SEFA": ["note"]}, "Notes to SEFA"), ["note"])

    def test_getkey_returns_empty_list_for_missing_key(self):
        self.assertEqual(getkey({}, "Notes to SEFA"), [])

    def test_resubmission_status_presentation(self):
        cases = (
            (
                RESUBMISSION_STATUS.DEPRECATED,
                {"friendly_name": "RESUBMITTED", "tag_color": "bg-red"},
            ),
            (
                RESUBMISSION_STATUS.MOST_RECENT.upper(),
                {"friendly_name": "MOST RECENT", "tag_color": "bg-green"},
            ),
            (RESUBMISSION_STATUS.UNKNOWN, {}),
            ("original", {}),
            ("", {}),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(resubmission_status_presentation(value), expected)

    def test_resubmission_type_presentation(self):
        cases = (
            (RESUBMISSION_TYPE.AUDIT_PDF, {"friendly_name": "Material"}),
            (
                RESUBMISSION_TYPE.NON_MATERIAL_PDF.upper(),
                {"friendly_name": "Non-Material"},
            ),
            (RESUBMISSION_TYPE.SFSAC_ONLY, {"friendly_name": "SF-SAC"}),
            ("unknown", {}),
            ("", {}),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(resubmission_type_presentation(value), expected)
