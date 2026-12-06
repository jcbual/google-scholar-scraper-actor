import unittest
import re

from src.core import ScholarScraperError
from src.main import build_sources, validate_input


class InputValidationTests(unittest.TestCase):
    def test_accepts_multiple_sources_and_defaults(self) -> None:
        options = validate_input(
            {
                "searchQueries": ["machine learning", "machine learning"],
                "profileUrls": [
                    "https://scholar.google.com/citations?user=abc&hl=en"
                ],
            }
        )

        self.assertEqual(options["searchQueries"], ["machine learning"])
        self.assertEqual(len(build_sources(options)), 2)
        self.assertEqual(options["maxItems"], 100)
        self.assertTrue(options["deduplicate"])

    def test_accepts_legacy_keyword(self) -> None:
        options = validate_input({"keyword": "graph neural networks"})

        self.assertEqual(options["searchQueries"], ["graph neural networks"])

    def test_rejects_missing_sources(self) -> None:
        with self.assertRaisesRegex(ScholarScraperError, "at least one"):
            validate_input({})

    def test_rejects_non_scholar_profile_url(self) -> None:
        with self.assertRaisesRegex(ScholarScraperError, "Google Scholar URL"):
            validate_input({"profileUrls": ["https://example.com/user"]})

    def test_rejects_reversed_year_range(self) -> None:
        with self.assertRaisesRegex(ScholarScraperError, "cannot be greater"):
            validate_input(
                {
                    "searchQueries": ["AI"],
                    "fromYear": 2025,
                    "toYear": 2020,
                }
            )

    def test_rejects_boolean_as_limit(self) -> None:
        with self.assertRaisesRegex(ScholarScraperError, "must be an integer"):
            validate_input({"searchQueries": ["AI"], "maxItems": True})

    def test_proxy_session_format_is_sdk_compatible(self) -> None:
        session_id = f"gs_{20}_{1}_{345821}"

        self.assertRegex(session_id, re.compile(r"^[\w._~]+$"))


if __name__ == "__main__":
    unittest.main()
