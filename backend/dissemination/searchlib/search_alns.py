from django.db.models import Q

from .search_general import report_timing

from collections import namedtuple as NT
import logging
import time

logger = logging.getLogger(__name__)

ALN = NT("ALN", "prefix, program")


def search_alns(general_results, params):
    t0 = time.time()

    full_alns, agency_numbers, extensions = _get_aln_parts(params.get("alns", []))
    if not (full_alns or agency_numbers or extensions):
        return general_results

    aln_q = _build_aln_q(full_alns, agency_numbers, extensions)
    filtered_general_results = general_results.filter(aln_q).distinct()

    t1 = time.time()
    report_timing("search_alns", params, t0, t1)

    return filtered_general_results


def _build_aln_q(full_alns, agency_numbers, extensions):
    """Build a filter for the agency numbers, extensions, and full ALNs."""
    q = Q()

    if full_alns:
        for full_aln in full_alns:
            q |= Q(federal_agency_prefix=full_aln.prefix) & Q(
                federal_award_extension=full_aln.program
            )

    if agency_numbers:
        q |= Q(federal_agency_prefix__in=[an.prefix for an in agency_numbers])

    if extensions:
        q |= Q(federal_award_extension__in=[ex.program for ex in extensions])

    return q


def _get_aln_parts(aln_params):
    """
    Extracts full ALNs, agency numbers, and extensions from the given list of strings.
    Example: [00.044, 20, 999] -> [(00, 044), (20, None), (None, 999)]
    If no period is present, it assumes 2 digit values are agency numbers and
    anything else is an extension.
    """
    full_alns = set()
    agency_numbers = set()
    extensions = set()

    for aln_param in aln_params:
        split_aln = aln_param.split(".")
        if len(split_aln) == 2:
            full_alns.update([ALN(split_aln[0], split_aln[1])])
        else:
            if len(aln_param) == 2:
                agency_numbers.update([ALN(aln_param, None)])
            else:
                extensions.update([ALN(None, aln_param)])

    return full_alns, agency_numbers, extensions
