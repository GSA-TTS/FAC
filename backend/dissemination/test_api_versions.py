from unittest.mock import call, mock_open, patch

from django.test import SimpleTestCase

from dissemination import api_versions


class ApiVersionTests(SimpleTestCase):
    def test_connection_string_depends_on_environment(self):
        with patch.object(api_versions, "settings") as settings:
            for environment in ("LOCAL", "TESTING"):
                with self.subTest(environment=environment):
                    settings.ENVIRONMENT = environment
                    self.assertEqual(
                        api_versions.get_conn_string(),
                        "dbname='postgres' user='postgres' port='5432' host='db'",
                    )
            settings.ENVIRONMENT = "PRODUCTION"
            settings.CONNECTION_STRING = "production-dsn"
            self.assertEqual(api_versions.get_conn_string(), "production-dsn")

    @patch("dissemination.api_versions.django_connection")
    def test_exec_sql_at_path_executes_file_contents(self, connection):
        with patch("builtins.open", mock_open(read_data="SELECT 1;")) as sql_file:
            api_versions.exec_sql_at_path("sql", "test.sql")
        sql_file.assert_called_once_with("sql/test.sql", "r")
        connection.cursor.return_value.__enter__.return_value.execute.assert_called_once_with(
            "SELECT 1;"
        )

    @patch("dissemination.api_versions.get_conn_string", return_value="test-dsn")
    @patch("dissemination.api_versions.connection")
    def test_exec_sql_uses_version_directory_and_autocommit(self, connection, dsn):
        with patch("builtins.open", mock_open(read_data="SELECT 2;")) as sql_file:
            api_versions.exec_sql("dissemination", "api_v1", "base.sql")
        connection.assert_called_once_with("test-dsn")
        self.assertTrue(connection.return_value.autocommit)
        sql_file.assert_called_once_with("dissemination/api/api_v1/base.sql", "r")
        connection.return_value.cursor.return_value.__enter__.return_value.execute.assert_called_once_with(
            "SELECT 2;"
        )

    @patch("dissemination.api_versions.exec_sql")
    def test_live_version_operations_run_sql_in_expected_order(self, execute):
        cases = (
            (
                api_versions.create_live_schemas,
                ["drop_schema.sql", "base.sql", "create_schema.sql"],
            ),
            (api_versions.drop_live_schema, ["drop_schema.sql"]),
            (api_versions.drop_live_views, ["drop_views.sql"]),
            (api_versions.create_live_views, ["drop_views.sql", "create_views.sql"]),
            (api_versions.create_functions, ["create_functions.sql"]),
            (api_versions.create_access_tables, ["create_access_tables.sql"]),
        )
        for location, versions in api_versions.live.items():
            for operation, filenames in cases:
                with self.subTest(location=location, operation=operation.__name__):
                    execute.reset_mock()
                    operation(location)
                    self.assertEqual(
                        execute.call_args_list,
                        [
                            call(location, version, filename)
                            for version in versions
                            for filename in filenames
                        ],
                    )

    @patch("dissemination.api_versions.exec_sql")
    def test_deprecation_drops_only_deprecated_versions(self, execute):
        for location, versions in api_versions.deprecated.items():
            with self.subTest(location=location):
                execute.reset_mock()
                api_versions.deprecate_schemas_and_views(location)
                self.assertEqual(
                    execute.call_args_list,
                    [
                        call(location, version, "drop_schema.sql")
                        for version in versions
                    ],
                )
