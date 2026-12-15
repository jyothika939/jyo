import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError

from reviewer import (
    _post_json,
    _parse_review,
    _review_prompt,
    detect_language,
    review_with_ai,
    run_static_checks,
    selected_static_checks,
    static_finding_counts,
)


class StaticChecksTests(unittest.TestCase):
    def test_python_runs_both_builtin_checks(self):
        self.assertEqual(
            selected_static_checks("Python"),
            ("flake8", "pylint"),
        )

    def test_non_python_and_auto_detect_skip_builtin_checks(self):
        for language in ("JavaScript", "Java", "C++", "Auto-detect"):
            with self.subTest(language=language):
                self.assertEqual(selected_static_checks(language), ())

    def test_reports_python_syntax_error(self):
        result = run_static_checks("def broken(:\n    pass\n")
        self.assertIsNotNone(result["syntax_error"])
        self.assertEqual(result["syntax_error"]["line"], 1)

    def test_accepts_valid_python_syntax(self):
        result = run_static_checks("def add(a, b):\n    return a + b\n")
        self.assertIsNone(result["syntax_error"])

    def test_handles_null_bytes_without_running_linters(self):
        result = run_static_checks("\x00", checks=())
        self.assertIsNotNone(result["syntax_error"])
        self.assertIsNone(result["flake8"])
        self.assertIsNone(result["pylint"])

    def test_runs_only_selected_static_checks(self):
        process = SimpleNamespace(returncode=0, stdout="", stderr="")
        with patch("reviewer.subprocess.run", return_value=process) as run:
            result = run_static_checks(
                "value = 1\n",
                checks=("flake8",),
            )
        run.assert_called_once()
        self.assertIsNotNone(result["flake8"])
        self.assertIsNone(result["pylint"])

    def test_counts_static_errors_and_warnings(self):
        self.assertEqual(
            static_finding_counts(
                {
                    "syntax_error": None,
                    "flake8": {
                        "available": True,
                        "output": (
                            "review.py:1:1: F401 unused import\n"
                            "review.py:2:1: W291 trailing whitespace"
                        ),
                    },
                    "pylint": {
                        "available": True,
                        "output": (
                            "review.py:3:0: E0602: undefined name\n"
                            "review.py:4:0: C0114: missing docstring"
                        ),
                    },
                }
            ),
            (2, 2),
        )

    def test_counts_flake8_and_pylint_findings_separately(self):
        results = {
            "syntax_error": None,
            "flake8": {
                "available": True,
                "output": (
                    "review.py:1:1: F401 unused import\n"
                    "review.py:2:1: E999 syntax error"
                ),
            },
            "pylint": {
                "available": True,
                "output": (
                    "review.py:3:0: C0114 missing docstring\n"
                    "review.py:4:0: W0611 unused import"
                ),
            },
        }
        self.assertEqual(static_finding_counts(results), (2, 2))


class LanguageDetectionTests(unittest.TestCase):
    def test_auto_detects_clear_language_samples(self):
        samples = (
            ("def add(a, b):\n    return a + b\n", "Python"),
            ("const items = [1, 2, 3];\nconsole.log(items);", "JavaScript"),
            ("interface User { name: string; }\n", "TypeScript"),
            ("public class Main {\n    public static void main(String[] args) {}\n}", "Java"),
            ("package main\nimport \"fmt\"\nfunc main() { fmt.Println(\"ok\") }", "Go"),
        )
        for code, expected in samples:
            with self.subTest(expected=expected):
                self.assertEqual(detect_language(code), expected)


class ParseReviewTests(unittest.TestCase):
    def test_normalizes_findings_and_rejects_invalid_severity(self):
        result = _parse_review(
            '{"summary":"Looks reasonable.","findings":['
            '{"title":"Handle empty input","severity":"urgent","line":2,'
            '"explanation":"The collection can be empty.",'
            '"suggestion":"Add a guard."}]}'
        )
        self.assertEqual(result["summary"], "Looks reasonable.")
        self.assertEqual(
            result["findings"][0]["severity"],
            "Info",
        )
        self.assertEqual(result["findings"][0]["line"], 2)

    def test_rejects_missing_findings(self):
        with self.assertRaises(RuntimeError):
            _parse_review('{"summary":"No findings key"}')

    def test_rejects_malformed_json_and_boolean_line_numbers(self):
        with self.assertRaises(RuntimeError):
            _parse_review("{")
        result = _parse_review(
            '{"summary":"","findings":[{"line":true}]}'
        )
        self.assertIsNone(result["findings"][0]["line"])

    def test_diff_prompt_requests_findings_for_changed_lines(self):
        prompt = _review_prompt(
            "diff -- src/example.py\n@@ -1 +1 @@\n-old\n+new",
            is_diff=True,
        )
        self.assertIn("introduced by the changes", prompt)
        self.assertIn("new-file line numbers", prompt)

    def test_code_fence_does_not_close_on_pasted_backticks(self):
        prompt = _review_prompt('value = """```python"""')
        self.assertIn("````python", prompt)

    def test_prompt_uses_selected_language_and_fence(self):
        prompt = _review_prompt(
            "const total = items.reduce((sum, item) => sum + item, 0);",
            language="JavaScript",
        )
        self.assertIn("Review the JavaScript source", prompt)
        self.assertIn("javascript", prompt)


class ProviderRequestTests(unittest.TestCase):
    def test_openai_request_has_a_bounded_output(self):
        response = {
            "choices": [{"message": {"content": '{"findings":[]}'}}]
        }
        with patch("reviewer._post_json", return_value=response) as post_json:
            review_with_ai(
                "value = 1",
                "OpenAI",
                "private-key",
                "gpt-6-luna",
            )
        payload = post_json.call_args.args[2]
        self.assertEqual(payload["max_completion_tokens"], 1200)

    def test_gemini_key_is_sent_in_a_header_with_output_limit(self):
        response = {
            "candidates": [
                {"content": {"parts": [{"text": '{"findings":[]}'}]}}
            ]
        }
        with patch("reviewer._post_json", return_value=response) as post_json:
            review_with_ai(
                "value = 1",
                "Gemini",
                "private-key",
                "gemini-4-hydrogen",
            )
        url, headers, payload = post_json.call_args.args
        self.assertTrue(url.endswith(":generateContent"))
        self.assertNotIn("private-key", url)
        self.assertEqual(headers["x-goog-api-key"], "private-key")
        self.assertEqual(
            payload["generationConfig"]["maxOutputTokens"],
            1200,
        )

    def test_provider_error_body_is_read_with_a_limit_and_not_shown(self):
        class ErrorBody:
            read_limit = None

            def read(self, limit):
                self.read_limit = limit
                return b"secret provider detail"

            def close(self):
                pass

        body = ErrorBody()
        error = HTTPError(
            "https://api.example.test",
            429,
            "Too many requests",
            {},
            body,
        )
        with patch("reviewer.urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "HTTP 429") as raised:
                _post_json("https://api.example.test", {}, {})
        self.assertLessEqual(body.read_limit, 1024)
        self.assertNotIn("secret provider detail", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
