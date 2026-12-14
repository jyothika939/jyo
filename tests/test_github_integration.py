import json
import unittest
from unittest.mock import patch

from github_integration import (
    fetch_pull_request,
    parse_pull_request_reference,
)


class ParsePullRequestReferenceTests(unittest.TestCase):
    def test_parses_url_and_repository_reference(self):
        self.assertEqual(
            parse_pull_request_reference(
                "https://github.com/example/project/pull/42"
            ),
            ("example", "project", 42),
        )
        self.assertEqual(
            parse_pull_request_reference(
                "https://github.com/example/project/pull/42/files"
            ),
            ("example", "project", 42),
        )
        self.assertEqual(
            parse_pull_request_reference("example/project#7"),
            ("example", "project", 7),
        )

    def test_rejects_non_github_urls_and_invalid_numbers(self):
        for reference in (
            "https://github.example.com/example/project/pull/42",
            "example/project#0",
            "example/../project#42",
        ):
            with self.subTest(reference=reference):
                with self.assertRaises(ValueError):
                    parse_pull_request_reference(reference)


class FetchPullRequestTests(unittest.TestCase):
    def test_fetches_metadata_and_changed_file_patches(self):
        responses = [
            {"title": "Example change", "state": "open"},
            [
                {
                    "filename": "src/example.py",
                    "status": "modified",
                    "additions": 2,
                    "deletions": 1,
                    "patch": "@@ -1 +1,2 @@\n-old\n+new\n+added",
                }
            ],
        ]

        class FakeResponse:
            def __init__(self, value, remaining=4999):
                self.body = json.dumps(value).encode("utf-8")
                self.headers = {"X-RateLimit-Remaining": str(remaining)}

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _limit):
                return self.body

        with patch(
            "github_integration.urlopen",
            side_effect=[FakeResponse(value) for value in responses],
        ) as mocked_urlopen:
            result = fetch_pull_request(
                "https://github.com/example/project/pull/42",
                "test-token",
            )

        self.assertEqual(result["title"], "Example change")
        self.assertEqual(
            result["url"],
            "https://github.com/example/project/pull/42",
        )
        self.assertEqual(result["files"][0]["filename"], "src/example.py")
        self.assertEqual(result["rate_limit_remaining"], 4999)
        self.assertEqual(mocked_urlopen.call_count, 2)
        self.assertEqual(
            mocked_urlopen.call_args_list[0]
            .args[0]
            .get_header("Authorization"),
            "Bearer test-token",
        )


if __name__ == "__main__":
    unittest.main()
