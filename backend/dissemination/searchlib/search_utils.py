import json
import xxhash
import copy

import logging
import textwrap

import time
from math import ceil

import newrelic.agent

from config.settings import AGENCY_NAMES
from dissemination.search import search as search_sac
from dissemination.searchlib.audit_search import search as search_audit

logger = logging.getLogger(__name__)


def _add_search_params_to_newrelic(search_parameters):
    singles = [
        "start_date",
        "end_date",
        "auditee_state",
    ]

    multis = [
        "ueis_and_eins",
        "entity_names",
    ]

    singles.append("cog_or_oversight")
    multis.append("alns")

    newrelic.agent.add_custom_attributes(
        [(f"request.search.{k}", str(search_parameters[k])) for k in singles]
    )

    newrelic.agent.add_custom_attributes(
        [(f"request.search.{k}", ",".join(search_parameters[k])) for k in multis]
    )

    newrelic.agent.add_custom_attribute(
        "request.search.audit_years",
        ",".join([str(ay) for ay in search_parameters["audit_years"]]),
    )


def run_search(request, form_data):
    """
    Given cleaned form data, run the search.
    Returns the results QuerySet.
    """
    basic_parameters = {
        "audit_years": form_data["audit_years"],
        "auditee_state": form_data["auditee_state"],
        "end_date": form_data["end_date"],
        "entity_types": form_data["entity_types"],
        "fy_end_month": form_data["fy_end_month"],
        "entity_names": form_data["entity_names"],
        "report_ids": form_data["report_ids"],
        "start_date": form_data["start_date"],
        "ueis_and_eins": form_data["ueis_and_eins"],
        "order_by": form_data["order_by"],
        "order_direction": form_data["order_direction"],
    }

    search_parameters = basic_parameters.copy()

    advanced_parameters = {
        "cog_over_number": form_data["cog_over_number"],
        "alns": form_data["alns"],
        "cog_or_oversight": form_data["cog_or_oversight"],
        "direct_funding": form_data["direct_funding"],
        "federal_program_names": form_data["federal_program_names"],
        "finding_types": form_data["finding_types"],
        "major_program": form_data["major_program"],
        "passthrough_names": form_data["passthrough_names"],
        "type_requirements": form_data["type_requirements"],
        "resubmissions": form_data["resubmissions"],
    }
    search_parameters.update(advanced_parameters)

    _add_search_params_to_newrelic(search_parameters)

    return search_sac(request, search_parameters)


def create_cache_keys(form_data):
    """
    create a key used to get/set our cached results by:
    - create pure search string w/out 'limit' and 'page'
      - we hash it to get a unique id for that search
      - we use that hash in our cache keys
    - prefix that hash to identify a page_key and count_key
    """

    form_data_copy = copy.deepcopy(form_data)
    page_number = form_data_copy.pop("page", 1)
    limit_number = form_data_copy.pop("limit", 30)

    # form_data_search represents a pure search form w/out 'limit' and 'page'
    form_data_search = json.dumps(form_data_copy, default=str)

    hex_digest = xxhash.xxh64_hexdigest(form_data_search.encode("utf-8"))

    search_hash = f"search:{hex_digest}"
    count_key = f"count:{search_hash}"

    page_prefix_tag = f"page:{page_number}:limit:{limit_number}"
    page_key = f"{page_prefix_tag}:{search_hash}"

    logger.info(
        f"CACHE: cache_keys --> page_key: [{page_key}], count_key: [{count_key}]"
    )
    return page_key, count_key


# TODO: Update Post SOC Launch -> This can go
def populate_cog_over_name(results):
    agency_names = AGENCY_NAMES
    for result in results:
        if result.get("oversight_agency"):
            agency_code = result.get("oversight_agency")
            agency_name = agency_names.get(agency_code, agency_code)
            agency_info = "\n".join(
                textwrap.wrap(agency_code + " - " + agency_name + " (OVER)", width=20)
            )
            result.update(agency_name=agency_info)
        elif result.get("cognizant_agency"):
            agency_code = result.get("cognizant_agency")
            agency_name = agency_names.get(agency_code)
            agency_info = "\n".join(
                textwrap.wrap(agency_code + " - " + agency_name + " (COG)", width=20)
            )
            result.update(agency_name=agency_info)
    return results


def audit_populate_cog_over_name(results):
    agency_names = AGENCY_NAMES
    for result in results:
        oversight_agency = result.audit.get("oversight_agency", "")
        cognizant_agency = result.audit.get("cognizant_agency", "")
        if oversight_agency:
            agency_code = oversight_agency
            agency_name = agency_names.get(oversight_agency, oversight_agency)
            result.audit.update(
                {
                    "agency_name": "\n".join(
                        textwrap.wrap(
                            agency_code + " - " + agency_name + " (OVER)", width=20
                        )
                    )
                }
            )
        elif cognizant_agency:
            agency_code = cognizant_agency
            agency_name = agency_names.get(cognizant_agency, cognizant_agency)
            result.audit.update(
                {
                    "agency_name": "\n".join(
                        textwrap.wrap(
                            agency_code + " - " + agency_name + " (COG)", width=20
                        )
                    )
                }
            )
    return results


# TODO: Update Post SOC Launch -> Pull out the extra search, logging.
def _compare_searches(request, search_parameters):
    audit_t0 = time.time()
    audit_results = search_audit(search_parameters)
    audit_count = audit_results.count()
    audit_t1 = time.time()

    sac_t0 = time.time()
    sac_results = search_sac(request, search_parameters)
    sac_results_count = sac_results.count()
    sca_t1 = time.time()

    audit_duration = int(ceil((audit_t1 - audit_t0) * 1000))
    sac_duration = int(ceil((sca_t1 - sac_t0) * 1000))

    logger.info("=========== SOT Search Data ======================")
    logger.info(f"Audit Count: {audit_count} Duration: {audit_duration} ms")
    logger.info(f"SAC Count: {sac_results_count} Duration: {sac_duration} ms")
    # Only log the query if mismatched
    if audit_count != sac_results_count:
        logger.error("!!!!!!! Search Mismatch !!!!!!!")
        logger.info(f"Audit Query: {audit_results.query}")
        logger.info(f"SAC Query: {sac_results.query}")
    logger.info("===================================================")

    mismatch = 0 if audit_count == sac_results_count else 1

    metrics = _generate_metrics(audit_duration, sac_duration, mismatch)
    newrelic.agent.record_custom_metrics(metrics)

    return audit_results


def _generate_metrics(audit_duration, sac_duration, mismatch):
    yield "Custom/Search/AuditSearchDuration", audit_duration
    yield "Custom/Search/AuditSearchDuration", sac_duration
    yield "Custom/Search/Mismatch", mismatch
    yield "Custom/Search/PerformanceDelta", sac_duration - audit_duration
