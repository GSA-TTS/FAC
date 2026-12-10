import re

from django.test import SimpleTestCase

from config.converters import PublicDataPathConverter


class PublicDataPathConverterTests(SimpleTestCase):
    def test_preserves_public_data_path(self):
        converter = PublicDataPathConverter()
        path = "data/2024/audit-data_01.csv"
        self.assertIsNotNone(re.fullmatch(converter.regex, path))
        self.assertEqual(converter.to_python(path), path)
        self.assertEqual(converter.to_url(path), path)

    def test_rejects_invalid_path_syntax(self):
        for path in ("", "a", "2024/file.csv", "/data.csv", "data file.csv"):
            with self.subTest(path=path):
                self.assertIsNone(re.fullmatch(PublicDataPathConverter.regex, path))
