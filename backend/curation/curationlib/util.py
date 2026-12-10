import logging
import sys

from users.models import StaffUser

logger = logging.getLogger(__name__)


def exit_if_not_staff_user(email):
    """
    Exits if the given email doesn't belong to a staff member
    """
    try:
        ok_staff_user = StaffUser.objects.get(staff_email=email)
    except StaffUser.DoesNotExist:
        logger.error(f"Staff user {email} does not exist")
        ok_staff_user = False

    if not ok_staff_user:
        sys.exit(-1)


def order_reports_key(report):
    """
    Returns a tuple of the latest submitted date and the report ID. Generally
    used as the comparator for sorted().
    """
    for i, transition_name in enumerate(list(reversed(report.transition_name))):
        if transition_name == "submitted":
            return (
                list(reversed(report.transition_date))[i],
                report.report_id,
            )
