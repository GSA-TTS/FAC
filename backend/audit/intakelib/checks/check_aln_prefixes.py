import logging
import re
from django.conf import settings

from django.core.exceptions import ValidationError
from ..intermediate_representation import (
    get_range_by_name,
)
from ..common import get_message, build_cell_error_tuple

logger = logging.getLogger(__name__)


def check_aln_prefixes(ir):
    prefixes = get_range_by_name(ir, "federal_agency_prefix")
    errors = []

    for index, prefix in enumerate(prefixes["values"]):
        if not re.match(settings.REGEX_ALN_PREFIX, str(prefix)):
            errors.append(
                build_cell_error_tuple(
                    ir,
                    prefixes,
                    index,
                    get_message("check_aln_prefix_invalid"),
                )
            )

    if len(errors) > 0:
        raise ValidationError(errors)
