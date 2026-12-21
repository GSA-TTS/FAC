from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.db_url import get_db_url_from_vcap_services


class DatabaseUrlTests(SimpleTestCase):
    def test_selects_fac_db_among_other_services(self):
        uri = "postgres://postgres@db/postgres"
        services = {
            "aws-rds": [
                {"instance_name": "other-db", "credentials": {"uri": "unused"}},
                {"instance_name": "fac-db", "credentials": {"uri": uri}},
            ],
        }
        self.assertEqual(get_db_url_from_vcap_services(services), uri)

    def test_rejects_missing_or_empty_fac_db_url(self):
        cases = (
            {},
            {"aws-rds": [{"instance_name": "other-db"}]},
            {"aws-rds": [{"instance_name": "fac-db", "credentials": {"uri": ""}}]},
        )
        for services in cases:
            with self.subTest(services=services):
                with self.assertRaisesMessage(
                    ImproperlyConfigured, "Expected 'fac-db' URL."
                ):
                    get_db_url_from_vcap_services(services)
