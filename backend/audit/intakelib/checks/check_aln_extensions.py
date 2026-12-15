import logging
import re

from django.conf import settings

from audit.intakelib.intermediate_representation import (
    get_range_values_by_name,
    get_range_by_name,
)
from audit.intakelib.common import get_message, build_cell_error_tuple
from audit.models.constants import HHS_AGENCY_NUMBER

logger = logging.getLogger(__name__)


def check_aln_extensions(ir):
    prefixes = get_range_values_by_name(ir, "federal_agency_prefix")
    extensions = get_range_values_by_name(ir, "three_digit_extension")
    errors = []
    patterns = [
        settings.REGEX_RD_EXTENSION,
        settings.REGEX_THREE_DIGIT_EXTENSION,
        settings.REGEX_U_EXTENSION,
        rf"^{re.escape(settings.GSA_MIGRATION)}$",
    ]

    for index, ext in enumerate(extensions):
        ext_str = str(ext)

        # Valid if it matches any normal patterns OR if it's HHS with a
        # 3-letter pattern
        if any(re.match(pattern, ext_str) for pattern in patterns) or (
            prefixes[index] == HHS_AGENCY_NUMBER
            and re.match(
                settings.REGEX_THREE_LETTER_EXTENSION,
                ext_str,
            )
        ):
            continue
        else:
            errors.append(
                build_cell_error_tuple(
                    ir,
                    get_range_by_name(ir, "three_digit_extension"),
                    index,
                    get_message("check_aln_three_digit_extension_invalid"),
                )
            )

    return errors
