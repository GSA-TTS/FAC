from datetime import date
import logging
import math
import time
from urllib.parse import urlencode
from dissemination.views.CachedPaginator import CachedPaginator
from django.shortcuts import render, redirect
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import View
from django.urls import reverse
from dissemination.searchlib.cache_utils import get_django_cache, set_django_cache

from config.settings import (
    STATE_ABBREVS,
    SUMMARY_REPORT_DOWNLOAD_LIMIT,
    FINDINGS_SUMMARY_REPORT_DOWNLOAD_LIMIT,
)
from dissemination.forms.search_forms import SearchForm
from dissemination.search import gather_errors
from dissemination.searchlib.search_utils import (
    populate_cog_over_name,
    run_search,
    create_cache_keys,
)
from dissemination.searchlib.search_resub_tags import (
    add_resub_tag_data,
)
from dissemination.views.utils import include_private_results
from support.decorators import newrelic_timing_metric
from users.permissions import is_federal_user

logger = logging.getLogger(__name__)

default_checked_audit_years = [
    date.today().year,
    date.today().year - 1,
]  # Auto-check this and last year


class Search(View):
    @method_decorator(csrf_exempt)
    def dispatch(self, *args, **kwargs):
        return super(Search, self).dispatch(*args, **kwargs)

    def _is_beta_search(self, request):
        return request.path == "/dissemination/search/beta/"

    @newrelic_timing_metric("search-advanced")
    def get(self, request, *args, **kwargs):
        # Not a search, just visiting the page
        if not request.GET:
            form = SearchForm()

            return render(
                request,
                "search.html",
                {
                    "form": form,
                    "form_user_input": {"audit_years": default_checked_audit_years},
                    "state_abbrevs": STATE_ABBREVS,
                    "summary_report_download_limit": SUMMARY_REPORT_DOWNLOAD_LIMIT,
                    "findings_report_download_limit": FINDINGS_SUMMARY_REPORT_DOWNLOAD_LIMIT,
                    "can_view_resubmissions": is_federal_user(request.user),
                },
            )

        # If any empty parameters were stripped, redirect to the cleaned URL to
        # prevent clutter in the user's address bar
        cleaned_query_string = self._clean_query_string(request)
        if cleaned_query_string:
            return redirect(f"{reverse('dissemination:Search')}?{cleaned_query_string}")

        time_starting_post = time.time()

        paginator_results = None
        results_count = None
        page = 1
        results = []
        context = {
            "include_private": include_private_results(request),
            "state_abbrevs": STATE_ABBREVS,
            "summary_report_download_limit": SUMMARY_REPORT_DOWNLOAD_LIMIT,
            "findings_report_download_limit": FINDINGS_SUMMARY_REPORT_DOWNLOAD_LIMIT,
            "can_view_resubmissions": is_federal_user(request.user),
        }

        # Obtain cleaned form data.
        form = SearchForm(request.GET)
        form.is_valid()  # Runs default cleaning functions AND "clean_*" functions in forms.py
        form_data = form.cleaned_data
        form_user_input = {k: v[0] if len(v) == 1 else v for k, v in form.data.lists()}

        # The form contains an error list. Gather custom error messages for certain fields.
        context["errors"] = gather_errors(form)

        # If the form failed to validate, don't search and return early with error messages.
        if not form.is_valid():
            return render(
                request,
                "search.html",
                context
                | {
                    "form": form,
                    "form_user_input": form_user_input,
                },
            )

        logger.info(f"Searching on fields: {form_data}")

        # Generate results on valid user input as a QuerySet of dictionaries
        results = run_search(request, form_data)

        # construct cache keys
        page_cache_key, count_cache_key = create_cache_keys(form_data)

        results_count = self._get_cached_results_count(results, count_cache_key)

        # Reset page number to one if the value already surpasses the number of feasible pages.
        page = form_data["page"]
        ceiling = math.ceil(results_count / form_data["limit"])
        if not page or page > ceiling or page < 1:
            page = 1

        logger.info(f"TOTAL: results_count: [{results_count}]")

        # The paginator object handles splicing the results to a one-page iterable and calculates which page numbers to show.
        paginator = CachedPaginator(
            object_list=results,
            per_page=form_data["limit"],
            pg_cache_key=page_cache_key,
            cnt_cache_key=count_cache_key,
        )
        paginator_results = paginator.get_page(page)
        paginator_results.adjusted_elided_pages = paginator.get_elided_page_range(
            page, on_each_side=1
        )

        # Reformat dates for pre-populating the USWDS date-picker.
        if form_data.get("start_date"):
            form_user_input["start_date"] = form_data["start_date"].strftime("%Y-%m-%d")
        if form_data.get("end_date"):
            form_user_input["end_date"] = form_data["end_date"].strftime("%Y-%m-%d")

        # Populate the agency name in cog/over field
        paginator_results = populate_cog_over_name(paginator_results)

        # Attach tag to each result so the template can use result.resubmission_tag
        if include_private_results(request):
            add_resub_tag_data(paginator_results.object_list)

        context = context | {
            "form_user_input": form_user_input,
            "form": form,
            "limit": form_data["limit"],
            "order_by": form_data["order_by"],
            "order_direction": form_data["order_direction"],
            "page": page,
            "results_count": results_count,
            "results": paginator_results,
            "alns_display": "\n".join(form_data["alns"]),
            "report_ids_display": "\n".join(form_data["report_ids"]),
            "ueis_and_eins_display": "\n".join(form_data["ueis_and_eins"]),
        }
        time_beginning_render = time.time()
        total_time_ms = int(
            math.ceil((time_beginning_render - time_starting_post) * 1000)
        )
        total_time_s = total_time_ms / 1000
        logger.info(f"Total time between post and render {total_time_ms}ms")
        return render(request, "search.html", context | {"total_time_s": total_time_s})

    def _get_cached_results_count(self, results, count_cache_key):
        """Return results_count from cache."""
        try:
            logger.info(f"CACHE: READ from cache key: {count_cache_key}")

            results_count = get_django_cache(count_cache_key)
            # results_count = cache.get(count_cache_key)

            if results_count is None:
                logger.info(
                    f"CACHE: WRITE 'results_count' to cache key: {count_cache_key}"
                )

                results_count = results.count()
                set_django_cache(count_cache_key, results_count)
                # cache.set(count_cache_key, results_count)
        except Exception as e:
            # fail silently
            logger.error(f"CACHE: FAIL for 'results_count' during READ/WRITE: {e}")

        return results_count

    def _clean_query_string(self, request):
        """
        Removes empty parameters from the given request URL
        """
        clean_params = []
        has_empty = False

        for key, values in request.GET.lists():
            for value in values:
                if value.strip():
                    clean_params.append((key, value))
                else:
                    has_empty = True

        if has_empty:
            return urlencode(clean_params)
        else:
            return None
