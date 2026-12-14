import unittest

from reviewer import _parse_review, run_static_checks


class StaticChecksTests(unittest.TestCase):
    def test_reports_python_syntax_error(self):
        result = run_static_checks("def broken(:\n    pass\n")
        self.assertIsNotNone(result["syntax_error"])
        self.assertEqual(result["syntax_error"]["line"], 1)

    def test_accepts_valid_python_syntax(self):
        result = run_static_checks("def add(a, b):\n    return a + b\n")
        self.assertIsNone(result["syntax_error"])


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


if __name__ == "__main__":
    unittest.main()
